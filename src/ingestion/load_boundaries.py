import os
from pathlib import Path
import geopandas as gpd
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()

DB_URL = os.getenv("DATABASE_URL")
if not DB_URL:
    raise ValueError("DATABASE_URL belum diset di .env")

# Naik 3 level: load_boundaries.py -> ingestion -> src -> root proyek
BASE_DIR = Path(__file__).resolve().parent.parent.parent
geojson_path = (
    BASE_DIR / "data" / "raw" / "boundaries" / "Kota_Tangerang_Selatan.geojson"
)

if not geojson_path.exists():
    raise FileNotFoundError(f"File tidak ditemukan: {geojson_path}")

gdf = gpd.read_file(geojson_path)
gdf = gdf.set_crs(epsg=4326) if gdf.crs is None else gdf.to_crs(epsg=4326)
gdf.columns = [c.lower() for c in gdf.columns]

invalid_count = (~gdf.is_valid).sum()
if invalid_count > 0:
    print(
        f"Peringatan: {invalid_count} geometri tidak valid, diperbaiki dengan make_valid()..."
    )
    gdf["geometry"] = gdf.geometry.make_valid()

engine = create_engine(DB_URL)
with engine.begin() as conn:
    gdf.to_postgis(
        "raw_tangsel_kelurahan",
        conn,
        schema="public",
        if_exists="replace",
        index=False,
    )

print(f"Berhasil import {len(gdf)} poligon ke public.raw_tangsel_kelurahan")
print("Kolom:", list(gdf.columns))
