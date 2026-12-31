-- Pairs each production stop that could be a maintenance stop with the work order that explains it.
-- Same machine, and the stop starts within {{ var('stop_match_minutes') }} minutes of the moment the order
-- says the machine went down (report time for breakdowns, start time for planned work).
-- A stop is paired with at most one order and an order with at most one stop.
with stops as (
    select stop_id, asset_id, started_at, ended_at
    from {{ ref('int_stops__cleaned') }}
    where cause_group in ('MANTENIMIENTO', 'OTROS')
      and asset_id <> 'DESCONOCIDO'
),

orders as (
    select
        order_number,
        asset_id,
        (order_type = 'CORRECTIVO_EMERGENCIA') as is_breakdown_order,
        case when order_type = 'CORRECTIVO_EMERGENCIA' then reported_at else started_at end as down_at
    from {{ ref('int_work_orders__classified') }}
    where machine_stopped
      and status <> 'CANCELADA'
      and asset_id <> 'DESCONOCIDO'
),

candidates as (
    select
        s.stop_id,
        s.ended_at as stop_ended_at,
        o.order_number,
        o.is_breakdown_order,
        abs({{ hours_between('o.down_at', 's.started_at') }}) * 60.0 as gap_minutes
    from stops as s
    inner join orders as o
        on o.asset_id = s.asset_id
        and o.down_at >= s.started_at - interval '{{ var("stop_match_minutes") }} minute'
        and o.down_at <= s.started_at + interval '{{ var("stop_match_minutes") }} minute'
),

best_per_stop as (
    select *
    from (
        select c.*, row_number() over (partition by c.stop_id order by c.gap_minutes, c.order_number) as stop_rank
        from candidates as c
    ) as ranked
    where stop_rank = 1
),

best_per_order as (
    select *
    from (
        select b.*, row_number() over (partition by b.order_number order by b.gap_minutes, b.stop_id) as order_rank
        from best_per_stop as b
    ) as ranked
    where order_rank = 1
)

select stop_id, order_number, is_breakdown_order, stop_ended_at, gap_minutes
from best_per_order
