-- 11 · ¿Coinciden los paros que registra producción con las órdenes de mantenimiento?
-- Question:  Do the stops logged by production agree with the work orders of maintenance?
-- Technique: reconciliation of two sources that describe the same events (anti-joins counted by year).
-- Reading:   stops without an order = work done without paperwork; orders without a stop = stops production
--            did not log. Both gaps are the reason why the two departments never report the same downtime.
with production as (
    select
        d.year_number,
        sum(case when s.is_maintenance_cause then 1 else 0 end) as maintenance_stops,
        sum(case when s.is_maintenance_cause and s.matched_order_number is null then 1 else 0 end) as stops_without_order,
        sum(case when s.cause_group = 'OTROS' and s.matched_order_number is not null then 1 else 0 end) as stops_coded_other_with_order,
        sum(case when s.is_maintenance_cause or s.matched_order_number is not null then s.stop_hours else 0 end) as hours_by_production
    from marts.fct_production_stops as s
    inner join marts.dim_date as d on d.date_day = s.date_day
    group by d.year_number
),

orders as (
    select
        d.year_number,
        count(*) as orders_that_stopped_production,
        sum(case when s.stop_id is null then 1 else 0 end) as orders_without_stop,
        sum(w.unplanned_downtime_hours + w.planned_downtime_hours) as hours_by_maintenance
    from marts.fct_work_orders as w
    inner join marts.dim_date as d on d.date_day = w.date_day
    left join marts.fct_production_stops as s on s.matched_order_number = w.order_number
    where w.unplanned_downtime_hours + w.planned_downtime_hours > 0
    group by d.year_number
)

select
    p.year_number,
    p.maintenance_stops,
    p.stops_without_order,
    p.stops_coded_other_with_order,
    o.orders_that_stopped_production,
    o.orders_without_stop,
    round(cast(100.0 * o.orders_without_stop / o.orders_that_stopped_production as numeric(18, 4)), 1) as orders_without_stop_pct,
    round(cast(p.hours_by_production as numeric(18, 4)), 0) as hours_by_production,
    round(cast(o.hours_by_maintenance as numeric(18, 4)), 0) as hours_by_maintenance,
    round(cast(100.0 * (p.hours_by_production / o.hours_by_maintenance - 1) as numeric(18, 4)), 1) as production_vs_maintenance_pct
from production as p
inner join orders as o on o.year_number = p.year_number
order by p.year_number;
