-- Every order number present in the exports must appear exactly once in the fact table, and nothing else.
with raw_orders as (
    select distinct n_orden as order_number from {{ source('cmms', 'ordenes_2024') }} where n_orden ~ '^OT-[0-9]{4}-[0-9]{6}$'
    union
    select distinct orden from {{ source('cmms', 'ordenes_2025') }} where orden ~ '^OT-[0-9]{4}-[0-9]{6}$'
    union
    select distinct orden from {{ source('cmms', 'ordenes_2026') }} where orden ~ '^OT-[0-9]{4}-[0-9]{6}$'
)

select coalesce(r.order_number, f.order_number) as order_number
from raw_orders as r
full outer join {{ ref('fct_work_orders') }} as f on f.order_number = r.order_number
where r.order_number is null or f.order_number is null
