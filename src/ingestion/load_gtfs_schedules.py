import os
import zipfile
import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
DB_URL = os.getenv("DATABASE_URL", "postgresql://postgres:mysecretpassword@localhost:5432/jabodetabek_transit")
engine = create_engine(DB_URL)
gtfs_path = "data/raw/gtfs/gtfs_transjakarta.zip"

with zipfile.ZipFile(gtfs_path, "r") as z:
    available_files = set(z.namelist())
    print("Isi arsip GTFS:", sorted(available_files))

    for table_name, file_name in [
        ("raw_tj_calendar", "calendar.txt"),
        ("raw_tj_calendar_dates", "calendar_dates.txt"),
        ("raw_tj_trips", "trips.txt"),
        ("raw_tj_stop_times", "stop_times.txt"),
    ]:
        if file_name in available_files:
            print(f"Memuat {file_name} -> {table_name}...")
            df = pd.read_csv(z.open(file_name), low_memory=False)
            df.to_sql(table_name, engine, if_exists="replace", index=False, chunksize=50000)
            print(f"   -> Selesai: {len(df):,} baris.")

# Buat indeks B-Tree untuk mempercepat join headway pagi vs malam
with engine.begin() as conn:
    conn.execute(text("CREATE INDEX IF NOT EXISTS idx_tj_stop_times_stop_id ON raw_tj_stop_times (stop_id);"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS idx_tj_stop_times_trip_id ON raw_tj_stop_times (trip_id);"))
    conn.execute(text("CREATE INDEX IF NOT EXISTS idx_tj_trips_route_id ON raw_tj_trips (route_id);"))

print("Ingestion jadwal GTFS & indexing selesai!")
