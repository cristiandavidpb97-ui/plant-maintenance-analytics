-- 06 · ¿Cuándo esperaron las reparaciones hidráulicas por repuestos?
-- Question:  When did hydraulic repairs wait for spare parts?
-- Technique: the CMMS has no "waiting" field, so it is derived: repair time on the clock minus hands-on time
--            (labour hours / technicians). Conditional aggregation gives the share of long waits per month and
--            a 3-month window smooths it (few failures per month make the monthly share jumpy).
-- Reading:   a run of months with a high share of long waits points to a stock problem, not to slow technicians.
with monthly as (
    select
        d.month_start,
        count(*) as hydraulic_failures,
        sum(case when w.wait_hours >= 8 then 1 else 0 end) as long_waits,
        avg(w.handson_hours) as mean_handson_hours,
        avg(w.wait_hours) as mean_wait_hours,
        avg(w.unplanned_downtime_hours) as mean_production_hours_lost
    from marts.fct_work_orders as w
    inner join marts.dim_component as c on c.component_id = w.component_id
    inner join marts.dim_date as d on d.date_day = w.date_day
    where w.is_failure
      and w.status = 'CERRADA'
      and c.system_id = 'HID'
    group by d.month_start
)

select
    month_start,
    hydraulic_failures,
    round(cast(mean_handson_hours as numeric(18, 4)), 2) as mean_handson_hours,
    round(cast(mean_wait_hours as numeric(18, 4)), 2) as mean_wait_hours,
    round(cast(100.0 * long_waits / hydraulic_failures as numeric(18, 4)), 1) as waits_over_8h_pct,
    round(cast(100.0 * sum(long_waits) over last_3_months / sum(hydraulic_failures) over last_3_months as numeric(18, 4)), 1) as waits_over_8h_3m_pct,
    round(cast(mean_production_hours_lost as numeric(18, 4)), 2) as mean_production_hours_lost
from monthly
window last_3_months as (order by month_start rows between 2 preceding and current row)
order by month_start;
