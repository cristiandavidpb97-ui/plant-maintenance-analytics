-- Grain: one row per machine and scheduled production shift.
-- scheduled_hours = unplanned_down_hours + planned_down_hours + operating_hours (tested).
with grid as (
    select
        a.asset_id,
        s.date_day,
        s.shift_id,
        {{ hours_between('s.shift_start', 's.shift_end') }} as scheduled_hours
    from {{ ref('dim_asset') }} as a
    inner join {{ ref('stg_prod__shift_calendar') }} as s
        on s.area_id = a.area_id
        and s.is_scheduled
        and s.date_day >= a.install_date
        and (a.retire_date is null or s.date_day <= a.retire_date)
    where a.asset_id <> 'DESCONOCIDO'
),

down as (
    select
        asset_id,
        date_day,
        shift_id,
        sum(case when downtime_type = 'NO_PROGRAMADO' then down_hours else 0 end) as unplanned_hours,
        sum(case when downtime_type = 'PROGRAMADO' then down_hours else 0 end) as planned_hours
    from {{ ref('int_downtime__by_shift') }}
    group by asset_id, date_day, shift_id
),

capped as (
    -- two jobs can overlap on the same machine (planned work started while a breakdown was still open):
    -- a shift never loses more than its own length, and unplanned downtime is counted first
    select
        g.asset_id,
        g.date_day,
        g.shift_id,
        g.scheduled_hours,
        case when coalesce(d.unplanned_hours, 0) > g.scheduled_hours then g.scheduled_hours else coalesce(d.unplanned_hours, 0) end as unplanned_down_hours,
        coalesce(d.planned_hours, 0) as planned_hours
    from grid as g
    left join down as d on d.asset_id = g.asset_id and d.date_day = g.date_day and d.shift_id = g.shift_id
)

select
    asset_id,
    date_day,
    shift_id,
    scheduled_hours,
    unplanned_down_hours,
    case when unplanned_down_hours + planned_hours > scheduled_hours then scheduled_hours - unplanned_down_hours else planned_hours end as planned_down_hours,
    case when unplanned_down_hours + planned_hours >= scheduled_hours then 0 else scheduled_hours - unplanned_down_hours - planned_hours end as operating_hours
from capped
