-- Spare parts used, cleaned. One row per order and part; issues without a usable order stay one row per line.
with lines as (
    select * from {{ ref('stg_erp__parts_issues') }}
),

-- R14: exact copies of a line (same order, part, date and quantity) are warehouse double entries
ranked as (
    select
        l.*,
        row_number() over (partition by l.order_number, l.part_code, l.issue_date, l.quantity order by l.source_row) as copy_number
    from lines as l
    where l.order_number is not null
),

-- R15: returns (negative quantities) are netted against the issue of the same order and part
netted as (
    select
        order_number,
        part_code,
        min(issue_date) as issue_date,
        sum(quantity) as quantity,
        max(unit_cost) as unit_cost,
        count(*) as n_lines,
        sum(case when quantity < 0 then 1 else 0 end) as n_return_lines
    from ranked
    where copy_number = 1
    group by order_number, part_code
    having sum(quantity) > 0
),

orders as (
    select order_number, asset_id from {{ ref('int_work_orders__classified') }}
)

select
    md5(n.order_number || '|' || n.part_code) as usage_id,
    n.order_number,
    -- R17: an order number that does not exist cannot be charged to a machine
    case when o.order_number is null then 'ORDEN_NO_EXISTE' else 'OK' end as order_match,
    coalesce(o.asset_id, 'DESCONOCIDO') as asset_id,
    n.part_code,
    n.issue_date,
    n.quantity,
    n.unit_cost,
    cast(n.quantity * n.unit_cost as numeric(18, 2)) as line_cost,
    n.n_lines,
    n.n_return_lines
from netted as n
left join orders as o on o.order_number = n.order_number

union all

select
    md5('SIN_ORDEN|' || cast(l.source_row as varchar)) as usage_id,
    cast(null as varchar) as order_number,
    'SIN_ORDEN' as order_match,
    'DESCONOCIDO' as asset_id,
    l.part_code,
    l.issue_date,
    l.quantity,
    l.unit_cost,
    cast(l.quantity * l.unit_cost as numeric(18, 2)) as line_cost,
    1 as n_lines,
    case when l.quantity < 0 then 1 else 0 end as n_return_lines
from lines as l
where l.order_number is null
