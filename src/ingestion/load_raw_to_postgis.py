import os
import zipfile
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.windows import from_bounds
import numpy as np
import h3
from shapely.geometry import Point, Polygon
from sqlalchemy import create_engine, text

DB_URL = os.getenv(
    "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/jabodetabek_transit"
)
engine = create_engine(DB_URL)

# Bounding Box Jabodetabek
MIN_LON, MIN_LAT, MAX_LON, MAX_LAT = 106.55, -6.50, 107.05, -6.05


def load_rail_nodes():
    print("1. Memuat rail_nodes.csv ke PostGIS...")
    df = pd.read_csv("data/raw/rail_nodes.csv")
    gdf = gpd.GeoDataFrame(
        df, geometry=gpd.points_from_xy(df["lon"], df["lat"]), crs="EPSG:4326"
    )
    gdf.to_postgis("raw_rail_nodes", engine, if_exists="replace", index=False)
    print(f"   -> Berhasil memuat {len(gdf)} simpul KRL/MRT.")


def load_gtfs_transjakarta():
    print("2. Mengekstrak GTFS TransJakarta (stops & routes)...")
    with zipfile.ZipFile("data/raw/gtfs/gtfs_transjakarta.zip", "r") as z:
        stops_df = pd.read_csv(z.open("stops.txt"))
        routes_df = pd.read_csv(z.open("routes.txt"))

    # Filter halte valid di dalam bbox Jabodetabek
    stops_df = stops_df.dropna(subset=["stop_lat", "stop_lon"])
    stops_df = stops_df[
        (stops_df["stop_lon"].between(MIN_LON, MAX_LON))
        & (stops_df["stop_lat"].between(MIN_LAT, MAX_LAT))
    ]
    stops_gdf = gpd.GeoDataFrame(
        stops_df,
        geometry=gpd.points_from_xy(stops_df["stop_lon"], stops_df["stop_lat"]),
        crs="EPSG:4326",
    )
    stops_gdf.to_postgis("raw_tj_stops", engine, if_exists="replace", index=False)
    routes_df.to_sql("raw_tj_routes", engine, if_exists="replace", index=False)
    print(
        f"   -> Berhasil memuat {len(stops_gdf)} halte dan {len(routes_df)} rute TransJakarta."
    )


def build_h3_population_grid(res=8):
    print(f"3. Memotong raster WorldPop & mengindeks ke grid H3 resolusi {res}...")
    tif_path = "data/raw/worldpop/idn_ppp_2020_UNadj.tif"
    with rasterio.open(tif_path) as src:
        window = from_bounds(MIN_LON, MIN_LAT, MAX_LON, MAX_LAT, src.transform)
        data = src.read(1, window=window)
        win_transform = src.window_transform(window)
        nodata = src.nodata

    rows, cols = np.where((data > 0) & (data != nodata))
    pops = data[rows, cols]
    xs, ys = rasterio.transform.xy(win_transform, rows, cols)

    h3_indices = [h3.latlng_to_cell(lat, lon, res) for lat, lon in zip(ys, xs)]
    pop_df = pd.DataFrame({"h3_index": h3_indices, "population": pops})
    agg_df = pop_df.groupby("h3_index", as_index=False)["population"].sum()

    def cell_to_poly(cell):
        # h3 v4 mengembalikan (lat, lon), Shapely membutuhkan (lon, lat)
        boundary = h3.cell_to_boundary(cell)
        return Polygon([(lon, lat) for lat, lon in boundary])

    agg_df["geometry"] = agg_df["h3_index"].apply(cell_to_poly)
    h3_gdf = gpd.GeoDataFrame(agg_df, geometry="geometry", crs="EPSG:4326")
    h3_gdf.to_postgis("raw_h3_population", engine, if_exists="replace", index=False)
    print(
        f"   -> Berhasil membuat {len(h3_gdf)} heksagon H3 dengan total populasi {h3_gdf['population'].sum():,.0f} jiwa."
    )


if __name__ == "__main__":
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
    load_rail_nodes()
    load_gtfs_transjakarta()
    build_h3_population_grid(res=8)
    print("Ingestion Phase 1 selesai!")
