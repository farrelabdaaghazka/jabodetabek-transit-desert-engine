SELECT
    stop_id,
    TRIM(stop_name) AS stop_name,
    stop_lat::DOUBLE PRECISION AS lat,
    stop_lon::DOUBLE PRECISION AS lon,
    ST_SetSRID(ST_MakePoint(stop_lon::DOUBLE PRECISION, stop_lat::DOUBLE PRECISION), 4326) AS geom_wgs84,
    ST_Transform(ST_SetSRID(ST_MakePoint(stop_lon::DOUBLE PRECISION, stop_lat::DOUBLE PRECISION), 4326), 32748) AS geom_utm48s
FROM {{ source('raw_transit', 'raw_tj_stops') }}
WHERE stop_lat IS NOT NULL AND stop_lon IS NOT NULL
