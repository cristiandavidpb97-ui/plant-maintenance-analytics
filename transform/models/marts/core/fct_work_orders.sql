-- Grain: one row per work order.
-- Measures of time are in hours, measures of money in COP.
with orders as (
    select * from {{ ref('int_work_orders__cleaned') }}
),

parts as (
    select order_number, sum(line_cost) as parts_cost
    from {{ ref('int_parts_issues__cleaned') }}
    where order_match = 'OK'
    group by order_number
),

downtime as (
    select order_number, sum(down_hours) as downtime_hours
    from {{ ref('int_downtime__by_shift') }}
    group by order_number
),

previous_failure as (
    -- previous breakdown of the same component on the same machine
    select
        order_number,
        lag(finished_at) over (partition by asset_id, component_id order by reported_at, order_number) as previous_finished_at
    from orders
    where is_failure and asset_id <> 'DESCONOCIDO' and component_id <> 'SIN_CLASIFICAR'
)

select
    o.order_number,
    o.asset_id,
    o.date_day,
    o.shift_id,
    o.order_type,
    o.component_id,
    o.failure_mode_id,
    o.technician_id,
    o.plan_code,
    o.priority,
    o.status,
    o.machine_stopped,
    o.is_corrective,
    o.is_failure,
    o.created_at,
    o.reported_at,
    o.scheduled_date,
    o.started_at,
    o.finished_at,
    o.response_hours,
    o.repair_hours,
    o.handson_hours,
    o.wait_hours,
    o.downtime_clock_hours,
    case when o.is_failure then coalesce(d.downtime_hours, 0) else 0 end as unplanned_downtime_hours,
    case when not o.is_failure then coalesce(d.downtime_hours, 0) else 0 end as planned_downtime_hours,
    o.n_technicians,
    coalesce(o.labour_hours, 0) as labour_hours,
    o.labour_cost,
    coalesce(p.parts_cost, 0) as parts_cost,
    o.external_cost,
    o.labour_cost + coalesce(p.parts_cost, 0) + o.external_cost as maintenance_cost,
    -- production lost while the machine was down in scheduled time (breakdowns only)
    cast(case when o.is_failure then coalesce(d.downtime_hours, 0) * a.downtime_cost_per_hour else 0 end as numeric(18, 2)) as downtime_cost,
    {{ hours_between('pf.previous_finished_at', 'o.reported_at') }} / 24.0 as days_since_same_failure,
    coalesce({{ hours_between('pf.previous_finished_at', 'o.reported_at') }} <= {{ var('repeat_failure_days') }} * 24, false) as is_repeat_failure,
    o.component_source,
    o.failure_mode_source,
    o.finish_source,
    o.asset_match,
    o.is_type_reclassified,
    o.is_dates_swapped,
    o.is_finish_year_fixed,
    o.is_finish_imputed,
    o.description
from orders as o
left join parts as p on p.order_number = o.order_number
left join downtime as d on d.order_number = o.order_number
left join previous_failure as pf on pf.order_number = o.order_number
left join {{ ref('dim_asset') }} as a on a.asset_id = o.asset_id
