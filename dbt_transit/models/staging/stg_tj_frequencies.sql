WITH source AS (
    SELECT * FROM {{ source('raw_transit', 'raw_tj_frequencies') }}
),
parsed AS (
    SELECT
        trip_id,
        start_time,
        end_time,
        headway_secs,
        ROUND(headway_secs / 60.0, 2) AS headway_minutes,
        SPLIT_PART(start_time, ':', 1)::INT AS start_hour,
        SPLIT_PART(end_time, ':', 1)::INT AS end_hour,
        CASE 
            WHEN SPLIT_PART(start_time, ':', 1)::INT <= 8 
             AND SPLIT_PART(end_time, ':', 1)::INT >= 6 THEN TRUE 
            ELSE FALSE 
        END AS serves_morning_peak,
        CASE 
            WHEN SPLIT_PART(end_time, ':', 1)::INT >= 21 THEN TRUE 
            ELSE FALSE 
        END AS serves_evening_return
    FROM source
)
SELECT * FROM parsed
