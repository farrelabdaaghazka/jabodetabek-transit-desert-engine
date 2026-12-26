{{ config(
    materialized='table',
    post_hook="create index if not exists idx_mart_h3_desert_g32748 on {{ this }} using gist (geom_32748)"
) }}

with h3_cells as (
    select
        h3_index,
        population,
        is_inside_tangsel,
        geom_wgs84 as geom_4326,
        geom_32748,
        st_centroid(geom_32748) as centroid_32748
    from {{ ref('stg_h3_population') }}
),

-- Panggil mart_transit_stops_unified langsung di LATERAL agar index GIST tetap terpakai
nearest_calc as (
    select
        h.h3_index,
        h.population,
        h.is_inside_tangsel,
        f.stop_uid as nearest_formal_stop_uid,
        f.network_tier as nearest_formal_tier,
        round(st_distance(h.centroid_32748, f.geom_32748)::numeric, 2) as dist_formal_m,
        o.stop_uid as nearest_formal_plus_osm_stop_uid,
        o.network_tier as nearest_formal_plus_osm_tier,
        round(st_distance(h.centroid_32748, o.geom_32748)::numeric, 2) as dist_formal_plus_osm_m,
        m.stop_uid as nearest_all_incl_manual_stop_uid,
        m.network_tier as nearest_all_incl_manual_tier,
        round(st_distance(h.centroid_32748, m.geom_32748)::numeric, 2) as dist_all_incl_manual_m,
        h.geom_4326,
        h.geom_32748
    from h3_cells h
    left join lateral (
        select stop_uid, network_tier, geom_32748
        from {{ ref('mart_transit_stops_unified') }}
        where scenario_tag = 'existing'
          and network_tier in ('formal_rail', 'formal_bus')
        order by geom_32748 <-> h.centroid_32748
        limit 1
    ) f on true
    left join lateral (
        select stop_uid, network_tier, geom_32748
        from {{ ref('mart_transit_stops_unified') }}
        where scenario_tag = 'existing'
          and network_tier in ('formal_rail', 'formal_bus', 'osm_informal')
        order by geom_32748 <-> h.centroid_32748
        limit 1
    ) o on true
    left join lateral (
        select stop_uid, network_tier, geom_32748
        from {{ ref('mart_transit_stops_unified') }}
        where scenario_tag = 'existing'
        order by geom_32748 <-> h.centroid_32748
        limit 1
    ) m on true
)

select
    nc.h3_index,
    nc.population,
    nc.is_inside_tangsel,
    nc.dist_formal_m,
    nc.dist_formal_plus_osm_m,
    nc.dist_all_incl_manual_m,
    (nc.dist_formal_m - nc.dist_formal_plus_osm_m) as reduction_from_osm_m,
    (nc.dist_formal_plus_osm_m - nc.dist_all_incl_manual_m) as reduction_manual_over_osm_m,
    (nc.dist_formal_m - nc.dist_all_incl_manual_m) as reduction_from_all_m,
    nc.nearest_formal_stop_uid,
    nc.nearest_formal_tier,
    nc.nearest_formal_plus_osm_stop_uid,
    nc.nearest_formal_plus_osm_tier,
    nc.nearest_all_incl_manual_stop_uid,
    nc.nearest_all_incl_manual_tier,
    case
        when nc.dist_formal_m <= 400 then 'walk_400m'
        when nc.dist_formal_m <= 800 then 'walk_800m'
        else 'transit_desert'
    end as tier_formal_only,
    case
        when nc.dist_formal_plus_osm_m <= 400 then 'walk_400m'
        when nc.dist_formal_plus_osm_m <= 800 then 'walk_800m'
        else 'transit_desert'
    end as tier_formal_plus_osm,
    case
        when nc.dist_all_incl_manual_m <= 400 then 'walk_400m'
        when nc.dist_all_incl_manual_m <= 800 then 'walk_800m'
        else 'transit_desert'
    end as tier_all_incl_manual,
    -- Kolom kalibrasi jalan kaki aktual (OSMnx)
    round(coalesce(cal.total_walk_m, nc.dist_all_incl_manual_m)::numeric, 2) as walk_m_all_incl_manual,
    round(cal.circuity_factor::numeric, 3) as circuity_factor_osmnx,
    coalesce(cal.route_status, 'not_in_tangsel_or_lt50m') as osmnx_route_status,
    case
        when coalesce(cal.total_walk_m, nc.dist_all_incl_manual_m) <= 400 then 'walk_400m'
        when coalesce(cal.total_walk_m, nc.dist_all_incl_manual_m) <= 800 then 'walk_800m'
        else 'transit_desert'
    end as tier_all_incl_manual_network,
    nc.geom_4326,
    nc.geom_32748
from nearest_calc nc
left join {{ source('raw_transit', 'raw_osmnx_walk_calibration') }} cal
  on nc.h3_index = cal.h3_index
