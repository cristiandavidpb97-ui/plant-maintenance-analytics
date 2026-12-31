-- The spare-part cost carried by the work orders equals the cost of the usage rows linked to an order.
with by_order as (
    select sum(parts_cost) as total from {{ ref('fct_work_orders') }}
),

by_usage as (
    select sum(line_cost) as total from {{ ref('fct_parts_usage') }} where order_match = 'OK'
)

select o.total as orders_total, u.total as usage_total
from by_order as o
cross join by_usage as u
where abs(o.total - u.total) > 1
