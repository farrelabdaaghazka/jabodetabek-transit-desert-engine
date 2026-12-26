{{ config(
    materialized='table',
    post_hook="create index if not exists idx_mart_stops_unified_g32748 on {{ this }} using gist (geom_32748)"
) }}

-- Area studi: batas Kota Tangerang Selatan + buffer 3 km (EPSG:32748)
with tangsel_union as (
    select st_union(st_transform(st_setsrid(geometry, 4326), 32748)) as geom_32748
    from {{ source('raw_transit', 'raw_tangsel_kelurahan') }}
),
tangsel_buffer as (
    select st_buffer(geom_32748, 3000) as buf_32748
    from tangsel_union
),

-- Tier 1A: Rel formal (KRL, MRT eksisting & skenario ekstensi)
rail_nodes as (
    select
        'rail|' || node_id::text as stop_uid,
        node_id::text as source_stop_id,
        trim(node_name) as stop_name,
        'formal_rail' as network_tier,
        mode as service_category,
        coalesce(nullif(trim(scenario::text), ''), 'existing') as scenario_tag,
        'high' as priority_tier,
        'official_curated' as data_confidence,
        'rail_nodes_curated' as data_source,
        1 as route_count,
        corridor::text as routes_served,
        geom_wgs84 as geom_4326,
        geom_utm48s as geom_32748
    from {{ ref('stg_rail_nodes') }}
),

-- Tier 1B: Bus formal GTFS TransJakarta
tj_stops as (
    select
        'tj|' || stop_id::text as stop_uid,
        stop_id::text as source_stop_id,
        stop_name,
        'formal_bus' as network_tier,
        'transjakarta_gtfs' as service_category,
        'existing' as scenario_tag,
        'high' as priority_tier,
        'official_gtfs' as data_confidence,
        'transjakarta_gtfs' as data_source,
        null::int as route_count,
        null::text as routes_served,
        geom_wgs84 as geom_4326,
        geom_utm48s as geom_32748
    from {{ ref('stg_tj_stops') }}
),

-- Tier 2: OSM Informal (1 baris per stop_node_id fisik, tanpa menghilangkan daftar rute)
osm_stops as (
    select
        'osm|' || stop_node_id::text as stop_uid,
        stop_node_id::text as source_stop_id,
        'OSM Stop ' || stop_node_id::text as stop_name,
        'osm_informal' as network_tier,
        case
            when bool_or(service_category = 'angkot_tangsel_border') then 'angkot_tangsel_border'
            when bool_or(service_category = 'township_shuttle') then 'township_shuttle'
            else min(service_category)
        end as service_category,
        'existing' as scenario_tag,
        case
            when bool_or(service_category = 'angkot_tangsel_border') then 'high'
            when bool_or(service_category = 'township_shuttle') then 'medium'
            else 'secondary'
        end as priority_tier,
        'crowd_osm' as data_confidence,
        'osm_overpass_unofficial' as data_source,
        count(distinct osm_relation_id)::int as route_count,
        string_agg(
            distinct coalesce(nullif(route_ref, 'NO_REF'), route_name),
            ', '
            order by coalesce(nullif(route_ref, 'NO_REF'), route_name)
        ) as routes_served,
        (array_agg(geom_4326 order by coalesce(stop_role = 'stop', false) desc, osm_relation_id))[1] as geom_4326,
        (array_agg(geom_32748 order by coalesce(stop_role = 'stop', false) desc, osm_relation_id))[1] as geom_32748
    from {{ ref('stg_osm_informal_stops') }}
    group by stop_node_id
),

-- Tier 3: Manual Angkot Feeders (normalisasi konsisten agar stop_uid selalu unik)
manual_stops as (
    select
        'manual|' || md5(lower(trim(stop_name))) as stop_uid,
        min(route_stop_key) as source_stop_id,
        min(trim(stop_name)) as stop_name,
        'manual_feeder' as network_tier,
        'angkot_manual' as service_category,
        'existing' as scenario_tag,
        case
            when bool_or(priority_tier = 'high') then 'high'
            else 'secondary'
        end as priority_tier,
        case
            when bool_or(data_status = 'verified_secondary') then 'manual_google_maps'
            else 'geocoded_osm'
        end as data_confidence,
        'manual_secondary' as data_source,
        count(distinct route_ref)::int as route_count,
        string_agg(distinct route_ref, ', ' order by route_ref) as routes_served,
        st_setsrid(st_makepoint(avg(lon), avg(lat)), 4326) as geom_4326,
        st_transform(st_setsrid(st_makepoint(avg(lon), avg(lat)), 4326), 32748) as geom_32748
    from {{ ref('stg_manual_angkot_stops') }}
    group by lower(trim(stop_name))
),

unioned as (
    select * from rail_nodes
    union all
    select * from tj_stops
    union all
    select * from osm_stops
    union all
    select * from manual_stops
)

select
    u.stop_uid,
    u.source_stop_id,
    u.stop_name,
    u.network_tier,
    u.service_category,
    u.scenario_tag,
    u.priority_tier,
    u.data_confidence,
    u.data_source,
    u.route_count,
    u.routes_served,
    st_intersects(u.geom_32748, t.geom_32748) as is_inside_tangsel,
    u.geom_4326,
    u.geom_32748
from unioned u
cross join tangsel_union t
cross join tangsel_buffer b
where u.geom_32748 is not null
  and not st_isempty(u.geom_32748)
  and st_intersects(u.geom_32748, b.buf_32748)
