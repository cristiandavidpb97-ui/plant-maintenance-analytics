-- 07 · ¿Funcionó el rediseño de sellos de la prensa PH-07?
-- Question:  Did the seal redesign on press PH-07 (15 March 2026) work?
-- Technique: before/after comparison with a control group. The other hydraulic presses did not get the change;
--            if their rate does not move, the drop on PH-07 is the redesign and not a quieter period.
-- Reading:   compare failures_per_1000h before and after, for the machine and for its peers.
with params as (
    select 'PH-07' as asset_id, 'PH' as class_id, 'HID' as system_id, cast('2026-03-15' as date) as change_date
),

exposure as (
    select
        case when f.asset_id = p.asset_id then 'PH-07' else 'Otras prensas hidráulicas' end as machine_group,
        case when f.date_day < p.change_date then '1. Antes' else '2. Después' end as period,
        sum(f.operating_hours) as operating_hours
    from marts.fct_asset_shift as f
    inner join marts.dim_asset as a on a.asset_id = f.asset_id
    cross join params as p
    where a.class_id = p.class_id
    group by 1, 2
),

failures as (
    select
        case when w.asset_id = p.asset_id then 'PH-07' else 'Otras prensas hidráulicas' end as machine_group,
        case when w.date_day < p.change_date then '1. Antes' else '2. Después' end as period,
        count(*) as failures,
        sum(w.unplanned_downtime_hours) as production_hours_lost,
        sum(w.maintenance_cost + w.downtime_cost) as total_cost
    from marts.fct_work_orders as w
    inner join marts.dim_asset as a on a.asset_id = w.asset_id
    inner join marts.dim_component as c on c.component_id = w.component_id
    cross join params as p
    where w.is_failure
      and a.class_id = p.class_id
      and c.system_id = p.system_id
    group by 1, 2
)

select
    e.machine_group,
    e.period,
    coalesce(f.failures, 0) as hydraulic_failures,
    round(cast(e.operating_hours as numeric(18, 4)), 0) as operating_hours,
    round(cast(1000.0 * coalesce(f.failures, 0) / e.operating_hours as numeric(18, 4)), 2) as failures_per_1000h,
    round(cast(coalesce(f.production_hours_lost, 0) / (e.operating_hours / 1000.0) as numeric(18, 4)), 1) as hours_lost_per_1000h,
    round(cast(coalesce(f.total_cost, 0) / 1000000.0 / (e.operating_hours / 1000.0) as numeric(18, 4)), 1) as cost_mcop_per_1000h
from exposure as e
left join failures as f on f.machine_group = e.machine_group and f.period = e.period
order by e.machine_group desc, e.period;
