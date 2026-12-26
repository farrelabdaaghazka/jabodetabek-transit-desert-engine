import os
from pathlib import Path
import geopandas as gpd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"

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


def load_layer(engine, file_path: Path, table_name: str, schema: str = "public"):
    if not file_path.exists():
        raise FileNotFoundError(f"File tidak ditemukan: {file_path}")

    gdf = gpd.read_file(file_path)
    if gdf.empty:
        raise ValueError(
            f"{file_path.name} kosong (0 baris). Abort agar tabel lama tidak tertimpa."
        )

    if gdf.crs is None:
        raise ValueError(f"{file_path.name} tidak memiliki CRS.")
    gdf = gdf.to_crs(epsg=4326)

    # Bersihkan geometri kosong & perbaiki geometri tidak valid bila ada
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].copy()
    invalid_count = (~gdf.geometry.is_valid).sum()
    if invalid_count > 0:
        print(
            f"  [WARN] Memperbaiki {invalid_count} geometri invalid di {file_path.name}"
        )
        gdf["geometry"] = gdf.geometry.make_valid()

    geom_types = gdf.geometry.geom_type.value_counts().to_dict()
    print(
        f"Loading {file_path.name} -> {schema}.{table_name} ({len(gdf)} baris, {geom_types}) ..."
    )

    gdf.to_postgis(
        name=table_name,
        con=engine,
        schema=schema,
        if_exists="replace",
        index=False,
    )

    # Pasang GIST spatial index untuk mempercepat query spasial PostGIS
    idx_name = f"idx_{table_name}_geom"
    with engine.begin() as conn:
        conn.execute(
            text(
                f'CREATE INDEX IF NOT EXISTS "{idx_name}" ON "{schema}"."{table_name}" USING GIST (geometry);'
            )
        )
    print(f"  OK: {schema}.{table_name} + GIST index ({idx_name})")


def main():
    engine = build_engine()
    try:
        load_layer(
            engine,
            PROCESSED_DIR / "osm_informal_routes_clean.geojson",
            "raw_osm_informal_routes",
        )
        load_layer(
            engine,
            PROCESSED_DIR / "osm_informal_stops_clean.geojson",
            "raw_osm_informal_stops",
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
