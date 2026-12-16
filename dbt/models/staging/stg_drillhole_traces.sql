-- Estaciones desurveyadas con nombres de columna con unidad.
select
    hole_id,
    depth as depth_m,
    x as x_m,
    y as y_m,
    z as z_msnm
from {{ source('gold_py', 'drillhole_traces') }}
