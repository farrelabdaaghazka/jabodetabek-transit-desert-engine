import os
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_CSV = PROCESSED_DIR / "generalized_cost_comparison.csv"

DEST_LON = 106.774937
DEST_LAT = -6.289254

PARAMS = {
    "vot_base_rp_per_hr": 25_000.0,
    "walk_time_weight": 1.5,
    "wait_time_weight": 1.8,
    "transfer_penalty_min": 4.0,
    "road_circuity_factor": 1.35,
    "walk_speed_kmh": 4.5,
    "transit_feeder_speed_kmh": 14.0,
    "motorbike_speed_kmh": 24.0,
    "ojol_speed_kmh": 22.0,
    "transit_wait_direct_min": 7.0,
    "transit_wait_feeder_min": 12.0,
    "ojol_wait_min": 5.0,
    "motor_access_park_min": 5.0,
    "angkot_fare_rp": 5_000.0,
    "main_transit_fare_rp": 3_500.0,
    "motor_fuel_rp_per_l": 10_000.0,
    "motor_km_per_l": 40.0,
    "motor_maint_rp_per_km": 150.0,
    "motor_parking_rp": 2_000.0,
    "ojol_base_fare_rp": 8_000.0,
    "ojol_per_km_rp": 2_500.0,
}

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


def load_cells(engine) -> pd.DataFrame:
    sql = text("""
        SELECT
            h3_index,
            population::double precision AS population,
            walk_m_all_incl_manual::double precision AS walk_access_m,
            nearest_all_incl_manual_tier AS access_tier,
            tier_all_incl_manual_network AS desert_tier,
            ST_Distance(
                ST_Centroid(geom_32748),
                ST_Transform(ST_SetSRID(ST_MakePoint(:lon, :lat), 4326), 32748)
            ) AS dist_to_dest_euclid_m
        FROM analytics.mart_h3_transit_desert
        WHERE is_inside_tangsel = true
    """)
    return pd.read_sql(sql, engine, params={"lon": DEST_LON, "lat": DEST_LAT})


def compute_gc(df: pd.DataFrame, p: dict) -> pd.DataFrame:
    out = df.copy()
    vot_min = p["vot_base_rp_per_hr"] / 60.0
    out["trip_road_km"] = (out["dist_to_dest_euclid_m"] / 1000.0) * p[
        "road_circuity_factor"
    ]

    needs_feeder = out["access_tier"].isin(["osm_informal", "manual_feeder"])
    walk_km = out["walk_access_m"] / 1000.0
    out["transit_walk_min"] = (walk_km / p["walk_speed_kmh"]) * 60.0
    out["transit_wait_min"] = np.where(
        needs_feeder, p["transit_wait_feeder_min"], p["transit_wait_direct_min"]
    )
    out["transit_iv_km"] = np.maximum(0.0, out["trip_road_km"] - walk_km)
    out["transit_iv_min"] = (
        out["transit_iv_km"] / p["transit_feeder_speed_kmh"]
    ) * 60.0
    out["transit_transfer_min"] = np.where(needs_feeder, p["transfer_penalty_min"], 0.0)
    out["transit_fare_rp"] = np.where(
        needs_feeder,
        p["angkot_fare_rp"] + p["main_transit_fare_rp"],
        p["main_transit_fare_rp"],
    )
    out["gc_transit_rp"] = out["transit_fare_rp"] + vot_min * (
        p["walk_time_weight"] * out["transit_walk_min"]
        + p["wait_time_weight"] * out["transit_wait_min"]
        + out["transit_transfer_min"]
        + out["transit_iv_min"]
    )

    motor_cost_per_km = (p["motor_fuel_rp_per_l"] / p["motor_km_per_l"]) + p[
        "motor_maint_rp_per_km"
    ]
    out["motor_iv_min"] = (out["trip_road_km"] / p["motorbike_speed_kmh"]) * 60.0
    out["gc_motor_rp"] = (
        out["trip_road_km"] * motor_cost_per_km
        + p["motor_parking_rp"]
        + vot_min * (out["motor_iv_min"] + p["motor_access_park_min"])
    )

    out["ojol_iv_min"] = (out["trip_road_km"] / p["ojol_speed_kmh"]) * 60.0
    out["ojol_fare_rp"] = (
        p["ojol_base_fare_rp"]
        + np.maximum(0.0, out["trip_road_km"] - 4.0) * p["ojol_per_km_rp"]
    )
    out["gc_ojol_rp"] = out["ojol_fare_rp"] + vot_min * (
        p["wait_time_weight"] * p["ojol_wait_min"] + out["ojol_iv_min"]
    )

    out["gc_transit_vs_motor_rp"] = out["gc_transit_rp"] - out["gc_motor_rp"]
    out["gc_transit_vs_ojol_rp"] = out["gc_transit_rp"] - out["gc_ojol_rp"]

    gc_cols = np.vstack([out["gc_transit_rp"], out["gc_motor_rp"], out["gc_ojol_rp"]])
    out["cheapest_mode_gc"] = np.array(["transit", "motor", "ojol"])[
        np.argmin(gc_cols, axis=0)
    ]
    return out


def wmean(group: pd.DataFrame, col: str) -> float:
    return float(np.average(group[col], weights=group["population"]))


def main():
    engine = build_engine()
    try:
        df = load_cells(engine)
    finally:
        engine.dispose()

    res = compute_gc(df, PARAMS)
    res.round(2).to_csv(OUTPUT_CSV, index=False)

    summary = pd.DataFrame(
        {
            "pop_weighted_mean_rp": [
                wmean(res, "gc_transit_rp"),
                wmean(res, "gc_motor_rp"),
                wmean(res, "gc_ojol_rp"),
            ],
            "median_rp": [
                res["gc_transit_rp"].median(),
                res["gc_motor_rp"].median(),
                res["gc_ojol_rp"].median(),
            ],
        },
        index=["Angkot+Transit", "Motor Pribadi", "Ojol"],
    )
    print(f"Saved: {OUTPUT_CSV} (OD: MRT Lebak Bulus)\n")
    print(summary.round(0).to_string())

    print("\nModa termurah (GC):")
    mode_stats = res.groupby("cheapest_mode_gc").agg(
        cells=("h3_index", "count"), pop=("population", "sum")
    )
    mode_stats["pop_pct"] = (mode_stats["pop"] / res["population"].sum() * 100).round(2)
    print(mode_stats.to_string())

    print("\nPer status desert (pop-weighted mean Rp):")
    tier_rows = []
    for tier, g in res.groupby("desert_tier"):
        tier_rows.append(
            {
                "desert_tier": tier,
                "cells": len(g),
                "gc_transit": wmean(g, "gc_transit_rp"),
                "gc_motor": wmean(g, "gc_motor_rp"),
                "gc_ojol": wmean(g, "gc_ojol_rp"),
                "diff_transit_minus_motor": wmean(g, "gc_transit_vs_motor_rp"),
            }
        )
    print(pd.DataFrame(tier_rows).set_index("desert_tier").round(0).to_string())


if __name__ == "__main__":
    main()
