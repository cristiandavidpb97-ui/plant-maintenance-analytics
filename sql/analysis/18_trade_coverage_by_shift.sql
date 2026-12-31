-- 18 · ¿Hay técnicos de cada especialidad cuando se necesitan?
-- Question:  Is every trade available when a machine needs it?
-- Technique: the same breakdown measures split by two dimensions (trade of the component and shift), with a
--            window function that compares each shift with the morning shift of the same trade.
-- Reading:   instrument technicians work the morning shift only. If their afternoon and night breakdowns lose
--            far more time than the morning ones, the gap is coverage, not skill.
with by_trade_and_shift as (
    select
        c.specialty,
        s.sort_order,
        s.shift_name_es as shift_name,
        count(*) as failures,
        percentile_cont(0.5) within group (order by w.response_hours * 60.0) as median_response_min,
        avg(w.unplanned_downtime_hours) as mean_hours_lost,
        sum(w.unplanned_downtime_hours) as hours_lost,
        sum(w.downtime_cost) as downtime_cost
    from marts.fct_work_orders as w
    inner join marts.dim_component as c on c.component_id = w.component_id
    inner join marts.dim_shift as s on s.shift_id = w.shift_id
    where w.is_failure
      and c.specialty in ('MEC', 'ELE', 'INS')
    group by c.specialty, s.sort_order, s.shift_name_es
)

select
    case specialty when 'MEC' then 'Mecánica' when 'ELE' then 'Eléctrica' else 'Instrumentación' end as trade,
    shift_name,
    failures,
    round(cast(median_response_min as numeric(18, 4)), 0) as median_response_min,
    round(cast(mean_hours_lost as numeric(18, 4)), 2) as mean_hours_lost,
    round(cast(100.0 * (mean_hours_lost / first_value(mean_hours_lost) over (partition by specialty order by sort_order) - 1) as numeric(18, 4)), 0) as vs_morning_pct,
    round(cast(hours_lost as numeric(18, 4)), 0) as hours_lost,
    round(cast(downtime_cost / 1000000.0 as numeric(18, 4)), 0) as downtime_cost_mcop
from by_trade_and_shift
order by specialty, sort_order;
