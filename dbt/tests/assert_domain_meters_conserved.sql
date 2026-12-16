-- Los metros por dominio de domain_stats coinciden con los segmentos con ensayo y dominio.
with expected as (
    select domain, sum(length_m) as meters
    from {{ ref('stg_intervals_merged') }}
    where sample_id is not null and domain is not null
    group by domain
)

select coalesce(e.domain, d.domain) as domain, e.meters, d.assayed_m
from expected as e
full outer join {{ ref('domain_stats') }} as d using (domain)
where e.meters is null or d.assayed_m is null or abs(e.meters - d.assayed_m) > 1e-6
