-- Una fila por sondaje (todos los collars, aunque no tengan ensayos).
with assayed as (
    select * from {{ ref('stg_intervals_merged') }} where sample_id is not null
),

assay_stats as (
    select
        hole_id,
        sum(length_m) as assayed_m,
        count(distinct sample_id) as n_samples,
        {{ wavg('au_ppb') }} as au_ppb_wavg,
        {{ wavg('ag_ppm') }} as ag_ppm_wavg,
        {{ wavg('as_ppm') }} as as_ppm_wavg,
        max(au_ppb) as au_ppb_max,
        {{ censored_pct() }} as au_censored_pct
    from assayed
    group by hole_id
),

domain_meters as (
    select hole_id, domain, sum(length_m) as meters
    from {{ ref('stg_intervals_merged') }}
    where domain is not null
    group by hole_id, domain
),

main_domain as (
    select hole_id, domain as main_domain
    from domain_meters
    qualify row_number() over (partition by hole_id order by meters desc, domain asc) = 1
),

trace_end as (
    select hole_id, z_msnm as z_end_msnm
    from {{ ref('stg_drillhole_traces') }}
    qualify row_number() over (partition by hole_id order by depth_m desc) = 1
)

select
    c.hole_id,
    c.x_m,
    c.y_m,
    c.z_msnm,
    c.campaign,
    c.hole_type,
    c.coord_quality,
    c.max_depth_m,
    t.z_end_msnm,
    coalesce(a.assayed_m, 0.0) as assayed_m,
    coalesce(a.n_samples, 0) as n_samples,
    a.au_ppb_wavg,
    a.ag_ppm_wavg,
    a.as_ppm_wavg,
    a.au_ppb_max,
    a.au_censored_pct,
    m.main_domain
from {{ ref('stg_collar') }} as c
left join assay_stats as a using (hole_id)
left join main_domain as m using (hole_id)
left join trace_end as t using (hole_id)
order by c.hole_id
