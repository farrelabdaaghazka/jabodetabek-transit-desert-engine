import requests
import geopandas as gpd
from shapely.geometry import LineString, Point
from pathlib import Path
from datetime import datetime, timezone

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
OUT_DIR = ROOT_DIR / "data" / "raw" / "osm"

# Bounding box Tangsel + buffer ~3 km (south, west, north, east)
BBOX = (-6.38, 106.60, -6.21, 106.82)
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
HEADERS = {"User-Agent": "jabodetabek-transit-desert-engine/1.0 (academic research)"}

QUERY = f"""
[out:json][timeout:60];
(
  relation["route"~"bus|share_taxi|minibus"]({BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]});
);
out geom;
"""


def fetch_overpass():
    last_err = None
    for url in OVERPASS_URLS:
        try:
            print(f"Fetching from {url} ...")
            resp = requests.post(url, data={"data": QUERY}, headers=HEADERS, timeout=90)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            print(f"Gagal di {url}: {e}")
            last_err = e
    raise RuntimeError(f"Semua endpoint Overpass gagal: {last_err}")


def fetch_osm_routes():
    data = fetch_overpass()
    osm_ts = data.get("osm3s", {}).get("timestamp_osm_base", "")
    fetched_at = datetime.now(timezone.utc).isoformat()
    elements = data.get("elements", [])
    print(f"Total relasi ditemukan: {len(elements)} (OSM base: {osm_ts})")

    route_rows, stop_rows = [], []

    for el in elements:
        if el.get("type") != "relation":
            continue
        tags = el.get("tags", {})
        base = {
            "osm_relation_id": el.get("id"),
            "ref": tags.get("ref", ""),
            "name": tags.get("name", ""),
            "from": tags.get("from", ""),
            "to": tags.get("to", ""),
            "fee": tags.get("fee", tags.get("charge", "")),
            "route_type": tags.get("route", ""),
            "operator": tags.get("operator", ""),
            "network": tags.get("network", ""),
            "data_source": "osm_overpass_unofficial",
            "osm_base_timestamp": osm_ts,
            "fetched_at_utc": fetched_at,
        }

        for m in el.get("members", []):
            role = m.get("role", "")
            m_type = m.get("type", "")
            geom = m.get("geometry")

            if m_type == "way" and geom and len(geom) >= 2:
                coords = [(pt["lon"], pt["lat"]) for pt in geom]
                route_rows.append({**base, "geometry": LineString(coords)})
            elif (
                m_type == "node"
                and any(k in role for k in ("stop", "platform"))
                and "lat" in m
                and "lon" in m
            ):
                stop_rows.append(
                    {
                        **base,
                        "stop_node_id": m.get("ref"),
                        "role": role,
                        "geometry": Point(m["lon"], m["lat"]),
                    }
                )

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    if route_rows:
        group_cols = [k for k in route_rows[0].keys() if k != "geometry"]
        gdf_routes = gpd.GeoDataFrame(route_rows, crs="EPSG:4326").dissolve(
            by=group_cols, as_index=False
        )
        routes_path = OUT_DIR / "osm_tangsel_routes.geojson"
        summary_path = OUT_DIR / "osm_tangsel_routes_summary.csv"

        gdf_routes.to_file(routes_path, driver="GeoJSON")
        summary = gdf_routes.drop(columns="geometry")
        summary.to_csv(summary_path, index=False)

        print(f"Rute tersimpan: {len(gdf_routes)} -> {routes_path}")
        print(
            summary[["ref", "name", "route_type", "operator", "network"]]
            .head(25)
            .to_string(index=False)
        )
    else:
        print("Tidak ada segmen way yang ditemukan.")

    if stop_rows:
        gdf_stops = gpd.GeoDataFrame(stop_rows, crs="EPSG:4326").drop_duplicates(
            subset=["osm_relation_id", "stop_node_id", "role"]
        )
        stops_path = OUT_DIR / "osm_tangsel_stops.geojson"
        gdf_stops.to_file(stops_path, driver="GeoJSON")
        print(f"Titik henti/platform tersimpan: {len(gdf_stops)} -> {stops_path}")
    else:
        print("Tidak ada titik henti/platform yang ditemukan.")


if __name__ == "__main__":
    fetch_osm_routes()
