-- Ningún sondaje tiene más metros ensayados que su largo (max_depth del collar).
select hole_id, assayed_m, max_depth_m
from {{ ref('drillhole_summary') }}
where assayed_m > max_depth_m + 1e-6
