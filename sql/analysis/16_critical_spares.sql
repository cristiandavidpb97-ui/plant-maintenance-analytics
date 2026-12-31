-- 16 · ¿Qué repuestos de entrega lenta conviene tener en stock?
-- Question:  Which slow-delivery spare parts are worth keeping in stock?
-- Technique: joins the parts used in breakdowns with the supplier lead time and with what those breakdowns
--            cost; the price of one unit on the shelf is compared with the lost production it protects.
-- Reading:   a part that takes weeks to arrive and shows up in expensive breakdowns is a critical spare,
--            even when little money is spent on it. hours_of_stop_that_pay_one_unit says how short a stop
--            already costs more than keeping one unit in stock.
with used_in_breakdowns as (
    select
        u.part_code,
        count(distinct u.order_number) as breakdowns,
        avg(w.wait_hours) as mean_wait_hours,
        sum(case when w.wait_hours >= 8 then 1 else 0 end) as breakdowns_with_long_wait,
        sum(w.unplanned_downtime_hours) as production_hours_lost,
        sum(w.downtime_cost) as downtime_cost
    from marts.fct_parts_usage as u
    inner join marts.fct_work_orders as w on w.order_number = u.order_number
    where w.is_failure
    group by u.part_code
)

select
    p.part_code,
    p.part_description,
    p.lead_time_days,
    p.is_imported,
    round(cast(p.unit_cost_2024 / 1000000.0 as numeric(18, 4)), 2) as unit_cost_mcop,
    b.breakdowns,
    b.breakdowns_with_long_wait,
    round(cast(b.mean_wait_hours as numeric(18, 4)), 1) as mean_wait_hours,
    round(cast(b.production_hours_lost as numeric(18, 4)), 0) as production_hours_lost,
    round(cast(b.downtime_cost / 1000000.0 as numeric(18, 4)), 0) as downtime_cost_mcop,
    round(cast(p.unit_cost_2024 / nullif(b.downtime_cost / nullif(b.production_hours_lost, 0), 0) as numeric(18, 4)), 1) as hours_of_stop_that_pay_one_unit
from used_in_breakdowns as b
inner join marts.dim_part as p on p.part_code = b.part_code
where p.lead_time_days >= 8
order by b.downtime_cost desc
limit 15;
