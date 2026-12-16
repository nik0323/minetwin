-- La suma de metros ensayados por campaña coincide con la suma por sondaje.
select c.total as by_campaign, h.total as by_hole
from (select coalesce(sum(assayed_m), 0) as total from {{ ref('campaign_stats') }}) as c
cross join (select coalesce(sum(assayed_m), 0) as total from {{ ref('drillhole_summary') }}) as h
where abs(c.total - h.total) > 1e-6
