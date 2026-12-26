SELECT
    node_id,
    node_name,
    mode,
    corridor,
    scenario,
    lat,
    lon,
    peak_headway_min,
    night_headway_min,
    ST_SetSRID(ST_MakePoint(lon, lat), 4326) AS geom_wgs84,
    ST_Transform(ST_SetSRID(ST_MakePoint(lon, lat), 4326), 32748) AS geom_utm48s
FROM {{ source('raw_transit', 'raw_rail_nodes') }}
