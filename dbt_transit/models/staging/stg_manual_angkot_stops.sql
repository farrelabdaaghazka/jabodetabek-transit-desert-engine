{{ config(
    materialized='table',
    post_hook="create index if not exists idx_stg_manual_angkot_g32748 on {{ this }} using gist (geom_32748)"
) }}

with source as (
    select * from {{ ref('manual_angkot_all_stops') }}
)

select
    md5(trim(route_ref) || '|' || stop_order::text) as route_stop_key,
    trim(route_ref) as route_ref,
    nullif(trim(priority_tier), '') as priority_tier,
    stop_order::int as stop_order,
    nullif(trim(stop_name), '') as stop_name,
    lat::double precision as lat,
    lon::double precision as lon,
    nullif(trim(data_source), '') as data_source,
    nullif(trim(data_status), '') as data_status,
    nullif(trim(notes), '') as notes,
    st_setsrid(st_makepoint(lon::double precision, lat::double precision), 4326) as geom_4326,
    st_transform(
        st_setsrid(st_makepoint(lon::double precision, lat::double precision), 4326),
        32748
    ) as geom_32748
from source
where lat is not null
  and lon is not null
  and lat between -6.6 and -6.0
  and lon between 106.4 and 107.0
