-- 10 · ¿Qué tan viejo es el trabajo pendiente?
-- Question:  How old is the open work at the export date?
-- Technique: age buckets with conditional aggregation.
-- Reading:   corrective orders open for more than 90 days are rarely real work: most were done and never
--            closed in the system. They inflate the backlog and hide the orders that do need attention.
with as_of as (
    select max(created_at) as export_at from marts.fct_work_orders
),

open_orders as (
    select
        t.sort_order,
        t.order_type_name_es as order_type,
        extract(epoch from (a.export_at - coalesce(cast(w.scheduled_date as timestamp), w.created_at))) / 86400.0 as age_days
    from marts.fct_work_orders as w
    inner join marts.dim_order_type as t on t.order_type = w.order_type
    cross join as_of as a
    where w.status in ('ABIERTA', 'EN_ESPERA_REPUESTO')
)

select
    order_type,
    count(*) as open_orders,
    sum(case when age_days <= 7 then 1 else 0 end) as up_to_7_days,
    sum(case when age_days > 7 and age_days <= 30 then 1 else 0 end) as from_8_to_30_days,
    sum(case when age_days > 30 and age_days <= 90 then 1 else 0 end) as from_31_to_90_days,
    sum(case when age_days > 90 then 1 else 0 end) as over_90_days,
    round(cast(percentile_cont(0.5) within group (order by age_days) as numeric(18, 4)), 0) as median_age_days
from open_orders
group by order_type, sort_order
order by sort_order;
