import time
import requests
import pandas as pd
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
CSV_PATH = ROOT_DIR / "dbt_transit" / "seeds" / "manual_angkot_all_stops.csv"

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
HEADERS = {
    "User-Agent": "jabodetabek-transit-desert-engine/1.0 (https://github.com/abvda/jabodetabek-transit-desert-engine)"
}

# Bounding box Jabodetabek selatan (left, top, right, bottom)
VIEWBOX = "106.55,-6.15,106.88,-6.45"


def query_nominatim(q: str):
    params = {
        "q": q,
        "format": "json",
        "limit": 1,
        "viewbox": VIEWBOX,
        "bounded": 1,
    }
    resp = requests.get(NOMINATIM_URL, params=params, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    return resp.json()


def geocode_place(place_name: str):
    clean_name = place_name.split("/")[0].strip()

    try:
        results = query_nominatim(f"{clean_name}, Tangerang Selatan, Banten, Indonesia")
        if not results:
            time.sleep(1.1)  # Jeda wajib sebelum request fallback
            results = query_nominatim(f"{clean_name}, Indonesia")

        if results:
            return (
                float(results[0]["lat"]),
                float(results[0]["lon"]),
                results[0].get("display_name", ""),
                "geocoded_osm",
            )
        return None, None, "", "geocode_failed"
    except requests.RequestException as e:
        print(f"    [ERROR] {place_name}: {e}")
        return None, None, "", "geocode_error"


def main():
    df = pd.read_csv(CSV_PATH)
    if "geocoded_display_name" not in df.columns:
        df["geocoded_display_name"] = ""

    # Hanya geocode baris yang belum punya koordinat / belum diverifikasi manual
    mask_todo = df["lat"].isna() | df["lon"].isna()
    unique_places = df.loc[mask_todo, "stop_name"].dropna().unique()

    if len(unique_places) == 0:
        print("Semua baris sudah memiliki koordinat. Tidak ada yang di-geocode.")
        return

    print(
        f"Geocoding {len(unique_places)} titik unik (estimasi ~{len(unique_places) * 1.5:.0f} detik)..."
    )
    for name in unique_places:
        lat, lon, display, status = geocode_place(name)
        idx = (df["stop_name"] == name) & mask_todo

        if lat is not None:
            df.loc[idx, "lat"] = lat
            df.loc[idx, "lon"] = lon
            df.loc[idx, "geocoded_display_name"] = display
        df.loc[idx, "data_status"] = status

        label = f"({lat:.6f}, {lon:.6f})" if lat is not None else status.upper()
        print(f"  - {name}: {label}")
        time.sleep(1.1)

    df.to_csv(CSV_PATH, index=False)
    print("\nSelesai! Ringkasan status:")
    print(df["data_status"].value_counts().to_string())

    failed = df[df["data_status"].isin(["geocode_failed", "geocode_error"])][
        "stop_name"
    ].unique()
    if len(failed) > 0:
        print("\nTitik gagal (isi manual dari Google Maps):")
        for f in failed:
            print(f"  - {f}")


if __name__ == "__main__":
    main()
