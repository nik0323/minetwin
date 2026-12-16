-- Collars con nombres de columna con unidad.
select
    hole_id,
    x as x_m,
    y as y_m,
    z as z_msnm,
    campaign,
    hole_type,
    coord_quality,
    max_depth as max_depth_m
from {{ source('silver', 'collar') }}
