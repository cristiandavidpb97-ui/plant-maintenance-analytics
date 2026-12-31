-- Grain: one row per week and kind of work. Backlog = work that should already be done at the end of the week.
--   Corrective work and improvements: created and not finished.
--   Preventive and predictive work:   past its scheduled date and not done (cancelled jobs are not backlog).
with weeks as (
    select distinct
        week_start,
        cast(week_start + interval '7 day' as timestamp) as week_end
    from {{ ref('dim_date') }}
),

orders as (
    select
        o.order_number,
        t.work_group,
        case
            when o.order_type in ('PREVENTIVO', 'PREDICTIVO') then cast(o.scheduled_date as timestamp)
            else o.created_at
        end as due_at,
        o.created_at,
        o.finished_at
    from {{ ref('fct_work_orders') }} as o
    inner join {{ ref('dim_order_type') }} as t on t.order_type = o.order_type
    where o.status <> 'CANCELADA'
),

cutoff as (
    select max(created_at) as last_created_at from orders
)

select
    w.week_start,
    o.work_group,
    count(*) as open_orders,
    avg({{ hours_between('o.due_at', 'w.week_end') }} / 24.0) as average_age_days,
    sum(case when {{ hours_between('o.due_at', 'w.week_end') }} > 30 * 24 then 1 else 0 end) as open_orders_over_30_days
from weeks as w
cross join cutoff as c
inner join orders as o
    on o.due_at < w.week_end
    and (o.finished_at is null or o.finished_at >= w.week_end)
where w.week_end <= c.last_created_at + interval '1 day'
group by w.week_start, o.work_group
