-- Una fila por campaña de perforación. Los sondajes sin campaña (hole_id fuera del patrón,
-- campaign NULL en silver) forman su propia fila con campaign NULL.
with assayed as (
    select s.*, c.campaign
    from {{ ref('stg_intervals_merged') }} as s
    inner join {{ ref('stg_collar') }} as c using (hole_id)
    where s.sample_id is not null
),

holes as (
    select campaign, count(*) as n_holes
    from {{ ref('stg_collar') }}
    group by campaign
),

assay_stats as (
    select
        campaign,
        count(distinct hole_id) as n_holes_assayed,
        sum(length_m) as assayed_m,
        count(distinct sample_id) as n_samples,
        {{ wavg('au_ppb') }} as au_ppb_wavg,
        {{ censored_pct() }} as au_censored_pct
    from assayed
    group by campaign
)

select
    h.campaign,
    h.n_holes,
    coalesce(a.n_holes_assayed, 0) as n_holes_assayed,
    coalesce(a.assayed_m, 0.0) as assayed_m,
    coalesce(a.n_samples, 0) as n_samples,
    a.au_ppb_wavg,
    a.au_censored_pct
from holes as h
left join assay_stats as a on h.campaign is not distinct from a.campaign
order by h.campaign nulls last
