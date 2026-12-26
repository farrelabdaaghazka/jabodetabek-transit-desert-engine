{{ config(
    materialized='table',
    post_hook="create index if not exists idx_stg_osm_inf_stops_g32748 on {{ this }} using gist (geom_32748)"
) }}

with source as (
    select * from {{ source('raw_transit', 'raw_osm_informal_stops') }}
)

select
    md5(
        coalesce(osm_relation_id::text, '') || '|' ||
        coalesce(stop_node_id::text, '') || '|' ||
        coalesce(trim(role), '')
    ) as route_stop_key,
    osm_relation_id::bigint as osm_relation_id,
    stop_node_id::bigint as stop_node_id,
    coalesce(nullif(trim(ref), ''), 'NO_REF') as route_ref,
    nullif(trim(name), '') as route_name,
    nullif(trim(operator), '') as operator_name,
    nullif(trim(network), '') as network_name,
    nullif(trim(route_type), '') as route_type,
    nullif(trim(service_category), '') as service_category,
    nullif(trim(role), '') as stop_role,
    nullif(trim(data_source), '') as data_source,
    osm_base_timestamp,
    st_setsrid(geometry, 4326) as geom_4326,
    st_transform(st_setsrid(geometry, 4326), 32748) as geom_32748
from source
where geometry is not null
  and not st_isempty(geometry)
