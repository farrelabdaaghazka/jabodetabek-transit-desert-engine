import os
from pathlib import Path

import numpy as np
import pandas as pd
import pyomo.environ as pyo
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

SWEEP_CSV = PROCESSED_DIR / "mclp_pareto_sweep.csv"
SELECTED_CSV = PROCESSED_DIR / "mclp_selected_hubs_default.csv"

TARGET_WALK_RADIUS_M = 1200.0  # Ubah ke 800.0 / 400.0 untuk uji radius ketat
FALLBACK_CIRCUITY = 1.497

P_SWEEP = [5, 10, 15, 20, 25, 30]
DEFAULT_P = 15

load_dotenv(ROOT_DIR / ".env")


def build_engine():
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        return create_engine(db_url, connect_args={"connect_timeout": 5})

    password = os.getenv("PGPASSWORD")
    if not password:
        raise EnvironmentError("DATABASE_URL atau PGPASSWORD tidak ditemukan di .env")

    url = URL.create(
        drivername="postgresql",
        username=os.getenv("PGUSER", "postgres"),
        password=password,
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", "5432")),
        database=os.getenv("PGDATABASE", "jabodetabek_transit"),
    )
    return create_engine(url, connect_args={"connect_timeout": 5})


def load_tangsel_cells(engine) -> pd.DataFrame:
    sql = text("""
        SELECT
            h3_index,
            population::double precision AS population,
            walk_m_all_incl_manual::double precision AS current_walk_m,
            COALESCE(circuity_factor_osmnx, :fallback)::double precision AS circuity_factor,
            tier_all_incl_manual_network AS desert_tier,
            ST_X(ST_Centroid(geom_32748)) AS cx,
            ST_Y(ST_Centroid(geom_32748)) AS cy
        FROM analytics.mart_h3_transit_desert
        WHERE is_inside_tangsel = true
        ORDER BY population DESC
    """)
    return pd.read_sql(sql, engine, params={"fallback": FALLBACK_CIRCUITY})


def build_distance_and_coverage(
    demand_df: pd.DataFrame, cand_df: pd.DataFrame, target_walk_m: float
):
    d_coords = demand_df[["cx", "cy"]].to_numpy()
    c_coords = cand_df[["cx", "cy"]].to_numpy()
    diff = d_coords[:, None, :] - c_coords[None, :, :]
    dist_matrix = np.sqrt((diff**2).sum(axis=2))

    # Radius Euclidean efektif per sel demand (i) berdasarkan circuity lokal
    eff_radii = target_walk_m / demand_df["circuity_factor"].to_numpy()
    coverage = {
        i: np.where(dist_matrix[i] <= eff_radii[i])[0].tolist()
        for i in range(len(demand_df))
    }
    return dist_matrix, eff_radii, coverage


def solve_mclp(
    demand_df: pd.DataFrame,
    n_candidates: int,
    coverage: dict[int, list[int]],
    p_limit: int,
):
    n_demand = len(demand_df)
    pop = demand_df["population"].to_dict()

    m = pyo.ConcreteModel()
    m.I = pyo.RangeSet(0, n_demand - 1)
    m.J = pyo.RangeSet(0, n_candidates - 1)
    m.x = pyo.Var(m.J, domain=pyo.Binary)
    m.y = pyo.Var(m.I, domain=pyo.Binary)

    m.obj = pyo.Objective(expr=sum(pop[i] * m.y[i] for i in m.I), sense=pyo.maximize)
    m.budget = pyo.Constraint(expr=sum(m.x[j] for j in m.J) <= p_limit)
    m.cover = pyo.Constraint(
        m.I,
        rule=lambda model, i: model.y[i] <= sum(model.x[j] for j in coverage[i]),
    )

    solver = pyo.SolverFactory("appsi_highs")
    res = solver.solve(m, tee=False)
    if res.solver.termination_condition != pyo.TerminationCondition.optimal:
        raise RuntimeError(
            f"Solver tidak optimal untuk p={p_limit}: {res.solver.termination_condition}"
        )

    selected_j = [j for j in m.J if pyo.value(m.x[j]) > 0.5]
    covered_i = [i for i in m.I if pyo.value(m.y[i]) > 0.5]
    return selected_j, covered_i, float(pyo.value(m.obj))


def main():
    engine = build_engine()
    try:
        all_df = load_tangsel_cells(engine)
    finally:
        engine.dispose()

    demand_df = all_df[all_df["desert_tier"] == "transit_desert"].reset_index(drop=True)
    cand_df = all_df.reset_index(drop=True)

    total_pop = demand_df["population"].sum()
    dist_matrix, eff_radii, coverage = build_distance_and_coverage(
        demand_df, cand_df, TARGET_WALK_RADIUS_M
    )

    avg_cands = np.mean([len(v) for v in coverage.values()])
    print(
        f"Demand (residual desert): {len(demand_df)} sel | Total pop: {total_pop:,.0f}"
    )
    print(f"Kandidat hub (Tangsel):   {len(cand_df)} sel")
    print(
        f"Target walk radius: {TARGET_WALK_RADIUS_M:.0f} m | "
        f"Median effective Euclidean: {np.median(eff_radii):.1f} m"
    )
    print(f"Rata-rata kandidat per sel demand: {avg_cands:.2f}\n")

    rows = []
    default_hubs = None

    for p in P_SWEEP:
        selected_j, covered_i, covered_pop = solve_mclp(
            demand_df, len(cand_df), coverage, p
        )
        rows.append(
            {
                "target_walk_radius_m": TARGET_WALK_RADIUS_M,
                "median_effective_euclid_m": round(float(np.median(eff_radii)), 1),
                "p_hubs": p,
                "covered_cells": len(covered_i),
                "covered_pop": round(covered_pop, 0),
                "covered_pop_pct_of_desert": round(100.0 * covered_pop / total_pop, 2),
            }
        )

        if p == DEFAULT_P:
            unique_counts = {j: 0 for j in selected_j}
            unique_pops = {j: 0.0 for j in selected_j}
            for i in covered_i:
                nearest_j = min(selected_j, key=lambda j: dist_matrix[i, j])
                unique_counts[nearest_j] += 1
                unique_pops[nearest_j] += demand_df.loc[i, "population"]

            hubs = cand_df.iloc[selected_j].copy()
            hubs["standalone_desert_cells"] = [
                sum(1 for i in range(len(demand_df)) if j in coverage[i])
                for j in selected_j
            ]
            hubs["assigned_unique_cells"] = [unique_counts[j] for j in selected_j]
            hubs["assigned_unique_pop"] = [round(unique_pops[j], 0) for j in selected_j]
            default_hubs = hubs.sort_values("assigned_unique_pop", ascending=False)

    sweep_df = pd.DataFrame(rows)
    sweep_df.to_csv(SWEEP_CSV, index=False)
    print("=== Hasil Sweep MCLP ===")
    print(sweep_df.to_string(index=False))

    if default_hubs is not None:
        default_hubs.to_csv(SELECTED_CSV, index=False)
        print(f"\nSaved {DEFAULT_P} zona prioritas: {SELECTED_CSV}")
        cols = [
            "h3_index",
            "desert_tier",
            "population",
            "standalone_desert_cells",
            "assigned_unique_cells",
            "assigned_unique_pop",
        ]
        print(default_hubs[cols].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
