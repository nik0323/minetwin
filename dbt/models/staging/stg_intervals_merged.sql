-- Segmentos de intervals_merged con nombres de columna con unidad.
select
    hole_id,
    depth_from as depth_from_m,
    depth_to as depth_to_m,
    length as length_m,
    sample_id,
    au_ppb,
    au_below_dl,
    ag_ppm,
    as_ppm,
    cu_ppm,
    zn_ppm,
    domain,
    domain_group
from {{ source('gold_py', 'intervals_merged') }}
