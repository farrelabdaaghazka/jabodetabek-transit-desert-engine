SELECT
    route_id,
    TRIM(route_short_name) AS route_short_name,
    TRIM(route_long_name) AS route_long_name,
    CASE 
        WHEN route_short_name ~ '^[0-9]+$' THEN 'BRT_Utama'
        WHEN route_short_name LIKE 'S%' OR route_short_name LIKE 'D%' OR route_short_name LIKE 'B%' OR route_short_name LIKE 'T%' THEN 'Lintas_Batas_Bodetabek'
        WHEN route_short_name LIKE 'JAK%' THEN 'Mikrotrans_JakLingko'
        ELSE 'Non_BRT_Feeder'
    END AS service_category
FROM {{ source('raw_transit', 'raw_tj_routes') }}
