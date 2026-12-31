-- Every period in which maintenance kept a machine stopped, as an interval. One row per order that stopped a machine.
--   NO_PROGRAMADO: breakdowns, from the report to the end of the repair (or to the export date if still open).
--   PROGRAMADO:    planned work that needs the machine stopped, from start to finish.
with orders as (
    select * from {{ ref('int_work_orders__cleaned') }}
    where machine_stopped
      and status <> 'CANCELADA'
      and asset_id <> 'DESCONOCIDO'
),

cutoff as (
    select cast(date_trunc('day', max(created_at)) + interval '1 day' as timestamp) as export_cutoff_at
    from {{ ref('int_work_orders__cleaned') }}
),

intervals as (
    select
        o.order_number,
        o.asset_id,
        'NO_PROGRAMADO' as downtime_type,
        o.reported_at as down_from,
        coalesce(o.finished_at, c.export_cutoff_at) as down_to
    from orders as o
    cross join cutoff as c
    where o.is_failure and o.reported_at is not null

    union all

    select
        o.order_number,
        o.asset_id,
        'PROGRAMADO' as downtime_type,
        o.started_at as down_from,
        o.finished_at as down_to
    from orders as o
    where not o.is_failure and o.started_at is not null and o.finished_at is not null
)

select
    order_number,
    asset_id,
    downtime_type,
    down_from,
    down_to,
    {{ hours_between('down_from', 'down_to') }} as clock_hours
from intervals
where down_to > down_from
