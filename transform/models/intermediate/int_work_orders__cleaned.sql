-- The cleaned work order: one row per order with every repair applied and flagged.
-- R08: closed orders without a finish date get one.
--   1. If production logged the stop of that job, its end is used, minus the usual delay between the end of
--      the repair and the moment production logs the restart (the median of the jobs where both are known).
--   2. Otherwise: start + labour hours / number of technicians (hands-on time).
with orders as (
    select * from {{ ref('int_work_orders__classified') }}
),

matches as (
    select order_number, is_breakdown_order, stop_ended_at
    from {{ ref('int_stops__matched') }}
),

restart_lag as (
    select
        m.is_breakdown_order,
        percentile_cont(0.5) within group (order by {{ hours_between('o.finished_at_fixed', 'm.stop_ended_at') }}) as lag_hours
    from matches as m
    inner join orders as o on o.order_number = m.order_number
    where o.finished_at_fixed is not null
      and not o.is_dates_swapped
      and not o.is_finish_year_fixed
    group by m.is_breakdown_order
),

imputed as (
    select
        o.*,
        case
            when o.finished_at_fixed is not null then o.finished_at_fixed
            when o.status = 'CERRADA' and o.started_at is not null and m.stop_ended_at is not null
                then case
                    when m.stop_ended_at - coalesce(l.lag_hours, 0) * interval '1 hour' > o.started_at
                        then m.stop_ended_at - coalesce(l.lag_hours, 0) * interval '1 hour'
                    else o.started_at
                end
            when o.status = 'CERRADA' and o.started_at is not null and o.labour_hours > 0 and o.n_technicians > 0
                then o.started_at + (o.labour_hours / o.n_technicians) * interval '1 hour'
        end as finished_at,
        case
            when o.finished_at_fixed is not null then 'REGISTRADO'
            when o.status = 'CERRADA' and o.started_at is not null and m.stop_ended_at is not null then 'IMPUTADO_PARO'
            when o.status = 'CERRADA' and o.started_at is not null and o.labour_hours > 0 and o.n_technicians > 0 then 'IMPUTADO_HORAS'
            else 'SIN_FECHA'
        end as finish_source
    from orders as o
    left join matches as m on m.order_number = o.order_number
    left join restart_lag as l on l.is_breakdown_order = m.is_breakdown_order
),

timed as (
    select
        i.*,
        (i.order_type = 'CORRECTIVO_EMERGENCIA' and i.machine_stopped) as is_failure,
        coalesce(i.reported_at, i.started_at, i.created_at) as event_at,
        {{ hours_between('i.reported_at', 'i.started_at') }} as response_hours_raw,
        {{ hours_between('i.started_at', 'i.finished_at') }} as repair_hours,
        case when i.n_technicians > 0 then i.labour_hours / i.n_technicians end as handson_hours
    from imputed as i
)

select
    order_number,
    asset_id,
    asset_raw,
    asset_match,
    order_type,
    order_type_logged,
    is_type_reclassified,
    is_corrective,
    is_failure,
    plan_code,
    priority,
    status,
    machine_stopped,
    component_id,
    component_source,
    component_id_inferred,
    component_id_logged,
    failure_mode_id,
    failure_mode_source,
    failure_mode_id_inferred,
    failure_mode_id_logged,
    technician_id,
    is_technician_alias,
    n_technicians,
    created_at,
    reported_at,
    scheduled_date,
    started_at,
    finished_at,
    finish_source,
    is_dates_swapped,
    is_finish_year_fixed,
    (finish_source in ('IMPUTADO_PARO', 'IMPUTADO_HORAS')) as is_finish_imputed,
    event_at,
    {{ production_date('event_at') }} as date_day,
    {{ shift_of('event_at') }} as shift_id,
    -- time from the report to the start of the work (only meaningful for corrective work)
    case when is_corrective and response_hours_raw < 0 then 0 when is_corrective then response_hours_raw end as response_hours,
    repair_hours,
    handson_hours,
    -- part of the repair that was not hands-on work: waiting for parts, for a specialist, for the next working day
    case
        when repair_hours is null or handson_hours is null then null
        when repair_hours - handson_hours < 0 then 0
        else repair_hours - handson_hours
    end as wait_hours,
    case when is_failure then {{ hours_between('reported_at', 'finished_at') }} end as downtime_clock_hours,
    labour_hours,
    is_labour_hours_reformatted,
    labour_cost,
    external_cost,
    description,
    n_copies,
    source_file,
    source_row
from timed
