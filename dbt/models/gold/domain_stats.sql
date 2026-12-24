-- Una fila por dominio geológico; solo segmentos con ensayo y dominio.
select
    domain,
    any_value(domain_group) as domain_group,
    sum(length_m) as assayed_m,
    count(distinct sample_id) as n_samples,
    count(distinct hole_id) as n_holes,
    {{ wavg('au_ppb') }} as au_ppb_wavg,
    {{ wavg('ag_ppm') }} as ag_ppm_wavg,
    {{ wavg('as_ppm') }} as as_ppm_wavg,
    {{ wavg('cu_ppm') }} as cu_ppm_wavg,
    {{ wavg('zn_ppm') }} as zn_ppm_wavg,
    {{ censored_pct() }} as au_censored_pct
from {{ ref('stg_intervals_merged') }}
where sample_id is not null and domain is not null
group by domain
order by domain
