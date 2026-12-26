WITH tangsel_union AS (
    SELECT ST_Union(ST_Transform(ST_SetSRID(geometry, 4326), 32748)) AS geom_32748
    FROM {{ source('raw_transit', 'raw_tangsel_kelurahan') }}
),
tangsel_buffer AS (
    SELECT ST_Buffer(geom_32748, 3000) AS buf_32748
    FROM tangsel_union
),
h3_projected AS (
    SELECT
        h3_index,
        population,
        ST_SetSRID(geometry, 4326) AS geom_wgs84,
        ST_Transform(ST_SetSRID(geometry, 4326), 32748) AS geom_32748
    FROM {{ source('raw_transit', 'raw_h3_population') }}
    WHERE geometry IS NOT NULL
      AND population > 0
)
SELECT
    h.h3_index,
    h.population,
    h.geom_wgs84,
    h.geom_32748,
    ST_Intersects(h.geom_32748, t.geom_32748) AS is_inside_tangsel
FROM h3_projected h
CROSS JOIN tangsel_union t
CROSS JOIN tangsel_buffer b
WHERE ST_Intersects(h.geom_32748, b.buf_32748)
