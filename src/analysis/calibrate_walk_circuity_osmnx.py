import os
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

GRAPH_CACHE_PATH = PROCESSED_DIR / "tangsel_walk_buffer3km.graphml"
OUTPUT_CSV = PROCESSED_DIR / "osmnx_circuity_all_cells.csv"

MIN_EUCLIDEAN_M = 50.0  # Hindari noise rasio di jarak sangat dekat

load_dotenv(ROOT_DIR / ".env")


def build_engine():
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        return create_engine(db_url)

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
    return create_engine(url)


def load_study_polygon_4326(engine):
    sql = text("""
        SELECT ST_Transform(
            ST_Buffer(
                ST_Union(ST_Transform(ST_SetSRID(geometry, 4326), 32748)),
                3000
            ),
            4326
        ) AS geometry
        FROM public.raw_tangsel_kelurahan
    """)
    gdf = gpd.read_postgis(sql, engine, geom_col="geometry")
    return gdf.geometry.iloc[0]


def load_or_download_walk_graph(engine):
    if GRAPH_CACHE_PATH.exists():
        print(f"Memuat cache graf jalan kaki: {GRAPH_CACHE_PATH.name} ...")
        G = ox.load_graphml(GRAPH_CACHE_PATH)
    else:
        print("Mengambil poligon Tangsel + buffer 3 km dari PostGIS ...")
        poly = load_study_polygon_4326(engine)
        print("Mengunduh jaringan jalan kaki dari OSMnx (1–3 menit pertama kali) ...")
        G = ox.graph_from_polygon(poly, network_type="walk", simplify=True)
        G = ox.project_graph(G, to_crs="EPSG:32748")

        n_before = len(G.nodes)
        largest_cc = max(nx.weakly_connected_components(G), key=len)
        G = G.subgraph(largest_cc).copy()
        dropped = n_before - len(G.nodes)
        print(
            f"Komponen terputus dibuang: {dropped:,} nodes ({dropped / n_before * 100:.2f}%)"
        )

        ox.save_graphml(G, GRAPH_CACHE_PATH)
        print(f"Graf disimpan ke {GRAPH_CACHE_PATH}")

    print(
        f"Graf siap: {len(G.nodes):,} nodes, {len(G.edges):,} edges (CRS: {G.graph.get('crs')})"
    )
    return G


def load_all_pairs(engine):
    sql = text("""
        SELECT
            h.h3_index,
            h.population,
            h.tier_all_incl_manual,
            h.dist_all_incl_manual_m::double precision AS euclidean_m,
            h.nearest_all_incl_manual_stop_uid AS stop_uid,
            h.nearest_all_incl_manual_tier AS stop_tier,
            ST_X(ST_Centroid(h.geom_32748)) AS origin_x,
            ST_Y(ST_Centroid(h.geom_32748)) AS origin_y,
            ST_X(s.geom_32748) AS dest_x,
            ST_Y(s.geom_32748) AS dest_y
        FROM analytics.mart_h3_transit_desert h
        JOIN analytics.mart_transit_stops_unified s
          ON h.nearest_all_incl_manual_stop_uid = s.stop_uid
        WHERE h.is_inside_tangsel = true
          AND h.dist_all_incl_manual_m >= :min_dist
    """)
    df = pd.read_sql(sql, engine, params={"min_dist": MIN_EUCLIDEAN_M})
    print(f"Total sel Tangsel dihitung (penuh, tanpa sampling): {len(df)}")
    print(df["tier_all_incl_manual"].value_counts().to_string())
    return df


def compute_circuity(G, df: pd.DataFrame) -> pd.DataFrame:
    origin_nodes, origin_snap_m = ox.nearest_nodes(
        G, X=df["origin_x"].values, Y=df["origin_y"].values, return_dist=True
    )
    dest_nodes, dest_snap_m = ox.nearest_nodes(
        G, X=df["dest_x"].values, Y=df["dest_y"].values, return_dist=True
    )

    G_und = G.to_undirected()

    net_dists = []
    statuses = []
    for u, v in zip(origin_nodes, dest_nodes):
        if u == v:
            net_dists.append(0.0)
            statuses.append("same_node")
            continue
        try:
            length_m = nx.shortest_path_length(G_und, u, v, weight="length")
            net_dists.append(float(length_m))
            statuses.append("ok")
        except nx.NetworkXNoPath:
            net_dists.append(np.nan)
            statuses.append("no_path")

    out = df.copy()
    out["origin_node"] = origin_nodes
    out["dest_node"] = dest_nodes
    out["origin_snap_m"] = np.round(origin_snap_m, 2)
    out["dest_snap_m"] = np.round(dest_snap_m, 2)
    out["network_walk_m"] = np.round(net_dists, 2)
    out["total_walk_m"] = np.round(
        out["network_walk_m"] + out["origin_snap_m"] + out["dest_snap_m"], 2
    )
    out["route_status"] = statuses
    out["circuity_factor"] = np.where(
        (out["route_status"] == "ok") & (out["euclidean_m"] > 0),
        out["total_walk_m"] / out["euclidean_m"],
        np.nan,
    )
    return out


def main():
    engine = build_engine()
    try:
        G = load_or_download_walk_graph(engine)
        df_pairs = load_all_pairs(engine)
    finally:
        engine.dispose()

    res = compute_circuity(G, df_pairs)
    res.to_csv(OUTPUT_CSV, index=False)

    valid = res[res["route_status"] == "ok"]
    print(f"\nHasil disimpan ke: {OUTPUT_CSV}")
    print("Status routing:")
    print(res["route_status"].value_counts().to_string())

    if len(valid) > 0:
        below_one = (valid["circuity_factor"] < 1.0).sum()
        print(
            f"\nAudit snapping: max origin_snap={valid['origin_snap_m'].max():.1f} m | "
            f"max dest_snap={valid['dest_snap_m'].max():.1f} m | "
            f"circuity < 1.0: {below_one} baris"
        )

        print(
            "\n=== Ringkasan Circuity Factor (Overall, total_walk_m / euclidean_m) ==="
        )
        print(f"n valid : {len(valid)}")
        print(f"Mean    : {valid['circuity_factor'].mean():.3f}")
        print(f"Median  : {valid['circuity_factor'].median():.3f}")
        print(
            f"IQR     : {valid['circuity_factor'].quantile(0.25):.3f} – {valid['circuity_factor'].quantile(0.75):.3f}"
        )
        print(f"P90     : {valid['circuity_factor'].quantile(0.90):.3f}")

        print("\n=== Ringkasan per Tier ===")
        summary = valid.groupby("tier_all_incl_manual")["circuity_factor"].agg(
            n="count",
            mean="mean",
            median="median",
            p75=lambda s: s.quantile(0.75),
            p90=lambda s: s.quantile(0.90),
        )
        print(summary.round(3).to_string())


if __name__ == "__main__":
    main()
