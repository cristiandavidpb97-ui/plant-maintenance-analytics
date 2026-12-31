-- Removing duplicates must not lose money: labour and external cost of the cleaned orders equal those of one copy per order.
with before_cleaning as (
    select sum(labour_cost) as labour_cost, sum(external_cost) as external_cost
    from {{ ref('int_work_orders__deduplicated') }}
),

after_cleaning as (
    select sum(labour_cost) as labour_cost, sum(external_cost) as external_cost
    from {{ ref('fct_work_orders') }}
)

select b.labour_cost, a.labour_cost as labour_cost_after
from before_cleaning as b
cross join after_cleaning as a
where abs(b.labour_cost - a.labour_cost) > 1
   or abs(b.external_cost - a.external_cost) > 1
