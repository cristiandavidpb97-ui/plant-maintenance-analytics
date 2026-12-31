-- What the indicators would say without the cleaning. One row per indicator, plant level, whole period.
-- "Naive" = the three exports stacked and read as they are: copies counted twice, order types as logged,
-- dates as typed, downtime measured on the clock instead of on scheduled production time.
with staged as (
    select
        s.*,
        (s.order_type_logged = 'CORRECTIVO_EMERGENCIA' and s.machine_stopped) as is_failure_naive
    from {{ ref('stg_cmms__work_orders') }} as s
),

naive_orders as (
    select
        count(*) as work_orders,
        sum(case when is_failure_naive then 1 else 0 end) as failures,
        avg(case when is_failure_naive then {{ hours_between('started_at_raw', 'finished_at_raw') }} end) as mttr_hours,
        sum(case when is_failure_naive then {{ hours_between('reported_at', 'finished_at_raw') }} else 0 end) as downtime_hours,
        sum(labour_cost + external_cost) as labour_and_external_cost
    from staged
),

naive_parts as (
    select sum(quantity * unit_cost) as parts_cost from {{ ref('stg_erp__parts_issues') }}
),

scheduled as (
    select
        sum(scheduled_hours) as scheduled_hours,
        sum(unplanned_down_hours) as unplanned_down_hours,
        sum(planned_down_hours) as planned_down_hours,
        sum(operating_hours) as operating_hours
    from {{ ref('fct_asset_shift') }}
),

clean_orders as (
    select
        count(*) as work_orders,
        sum(case when is_failure then 1 else 0 end) as failures,
        avg(case when is_failure then repair_hours end) as mttr_hours,
        sum(labour_cost + external_cost) as labour_and_external_cost
    from {{ ref('fct_work_orders') }}
),

clean_parts as (
    select sum(line_cost) as parts_cost from {{ ref('fct_parts_usage') }}
),

metrics as (
    select 1 as sort_order, 'work_orders' as metric_id, 'Órdenes de trabajo' as metric_name, 'órdenes' as unit,
           cast(n.work_orders as double precision) as naive_value, cast(c.work_orders as double precision) as clean_value
    from naive_orders as n cross join clean_orders as c
    union all
    select 2, 'failures', 'Fallas con paro de máquina', 'fallas', cast(n.failures as double precision), cast(c.failures as double precision)
    from naive_orders as n cross join clean_orders as c
    union all
    select 3, 'mttr_hours', 'MTTR (tiempo medio de reparación)', 'h', cast(n.mttr_hours as double precision), cast(c.mttr_hours as double precision)
    from naive_orders as n cross join clean_orders as c
    union all
    select 4, 'unplanned_downtime_hours', 'Horas de paro no programado', 'h', cast(n.downtime_hours as double precision), cast(s.unplanned_down_hours as double precision)
    from naive_orders as n cross join scheduled as s
    union all
    select 5, 'mtbf_hours', 'MTBF (tiempo medio entre fallas)', 'h',
           cast((s.scheduled_hours - n.downtime_hours) / n.failures as double precision),
           cast(s.operating_hours / c.failures as double precision)
    from naive_orders as n cross join clean_orders as c cross join scheduled as s
    union all
    select 6, 'availability', 'Disponibilidad', '%',
           cast(100.0 * (s.scheduled_hours - n.downtime_hours) / s.scheduled_hours as double precision),
           cast(100.0 * s.operating_hours / s.scheduled_hours as double precision)
    from naive_orders as n cross join scheduled as s
    union all
    select 7, 'maintenance_cost', 'Costo de mantenimiento', 'COP',
           cast(n.labour_and_external_cost + np.parts_cost as double precision),
           cast(c.labour_and_external_cost + cp.parts_cost as double precision)
    from naive_orders as n cross join naive_parts as np cross join clean_orders as c cross join clean_parts as cp
)

select
    sort_order,
    metric_id,
    metric_name,
    unit,
    naive_value,
    clean_value,
    case when clean_value <> 0 then 100.0 * (naive_value - clean_value) / clean_value end as naive_error_pct
from metrics
