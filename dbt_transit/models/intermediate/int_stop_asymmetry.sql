WITH stop_trips AS (
    SELECT DISTINCT
        st.stop_id,
        t.trip_id,
        t.route_id
    FROM {{ source('raw_transit', 'raw_tj_stop_times') }} st
    JOIN {{ source('raw_transit', 'raw_tj_trips') }} t 
        ON st.trip_id = t.trip_id
),
stop_freq AS (
    SELECT
        s.stop_id,
        s.stop_name,
        s.service_category,
        s.geom_wgs84,
        s.geom_utm48s,
        f.headway_minutes,
        f.serves_morning_peak,
        f.serves_evening_return
    FROM (
        SELECT 
            st.stop_id,
            st.stop_name,
            st.geom_wgs84,
            st.geom_utm48s,
            sp.trip_id,
            r.service_category
        FROM {{ ref('stg_tj_stops') }} st
        JOIN stop_trips sp ON st.stop_id = sp.stop_id
        JOIN {{ ref('stg_tj_routes') }} r ON sp.route_id = r.route_id
    ) s
    JOIN {{ ref('stg_tj_frequencies') }} f 
        ON s.trip_id = f.trip_id
)
SELECT
    stop_id,
    stop_name,
    geom_wgs84,
    geom_utm48s,
    COUNT(DISTINCT CASE WHEN serves_morning_peak THEN service_category END) AS morning_service_types,
    ROUND(AVG(CASE WHEN serves_morning_peak THEN headway_minutes END)::NUMERIC, 2) AS avg_morning_headway_min,
    ROUND(AVG(CASE WHEN serves_evening_return THEN headway_minutes END)::NUMERIC, 2) AS avg_evening_headway_min,
    COALESCE(
        ROUND((
            AVG(CASE WHEN serves_evening_return THEN headway_minutes END) - 
            AVG(CASE WHEN serves_morning_peak THEN headway_minutes END)
        )::NUMERIC, 2),
        999.00
    ) AS headway_asymmetry_penalty_min,
    CASE 
        WHEN AVG(CASE WHEN serves_evening_return THEN headway_minutes END) IS NULL THEN TRUE
        WHEN AVG(CASE WHEN serves_evening_return THEN headway_minutes END) > 20.0 THEN TRUE
        ELSE FALSE
    END AS is_evening_desert_stop
FROM stop_freq
GROUP BY stop_id, stop_name, geom_wgs84, geom_utm48s
