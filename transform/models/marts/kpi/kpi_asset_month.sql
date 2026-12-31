-- Grain: one row per machine and month. The reporting table behind the monthly indicators.
--   MTBF         = operating hours / number of breakdowns
--   MTTR         = repair hours of breakdowns / breakdowns with a repair time
--   Availability = operating hours / scheduled hours
-- Ratios are stored for convenience; to aggregate several machines or months, add up the
-- components and divide again (a mean of MTBFs is not the MTBF of the group).
with hours as (
    select
        asset_id,
        {{ month_start('date_day') }} as month_start,
        sum(scheduled_hours) as scheduled_hours,
        sum(unplanned_down_hours) as unplanned_down_hours,
        sum(planned_down_hours) as planned_down_hours,
        sum(operating_hours) as operating_hours
    from {{ ref('fct_asset_shift') }}
    group by asset_id, {{ month_start('date_day') }}
),

orders as (
    select
        asset_id,
        {{ month_start('date_day') }} as month_start,
        count(*) as work_orders,
        sum(case when is_failure then 1 else 0 end) as failures,
        sum(case when is_failure and is_repeat_failure then 1 else 0 end) as repeat_failures,
        sum(case when is_failure and repair_hours is not null then 1 else 0 end) as failures_with_repair_time,
        sum(case when is_failure then repair_hours else 0 end) as failure_repair_hours,
        sum(case when is_failure then response_hours else 0 end) as failure_response_hours,
        sum(case when is_failure then wait_hours else 0 end) as failure_wait_hours,
        sum(case when is_failure then downtime_clock_hours else 0 end) as failure_clock_hours,
        sum(labour_hours) as labour_hours,
        sum(case when order_type in ('CORRECTIVO_EMERGENCIA', 'CORRECTIVO') then labour_hours else 0 end) as reactive_labour_hours,
        sum(labour_cost) as labour_cost,
        sum(parts_cost) as parts_cost,
        sum(external_cost) as external_cost,
        sum(downtime_cost) as downtime_cost
    from {{ ref('fct_work_orders') }}
    where status <> 'CANCELADA'
    group by asset_id, {{ month_start('date_day') }}
),

loose_parts as (
    -- spare parts issued without a valid work order: real money that belongs to no machine
    select
        asset_id,
        {{ month_start('date_day') }} as month_start,
        sum(line_cost) as parts_cost_without_order
    from {{ ref('fct_parts_usage') }}
    where order_match <> 'OK'
    group by asset_id, {{ month_start('date_day') }}
),

keys as (
    select asset_id, month_start from hours
    union
    select asset_id, month_start from orders
    union
    select asset_id, month_start from loose_parts
)

select
    k.asset_id,
    k.month_start,
    coalesce(h.scheduled_hours, 0) as scheduled_hours,
    coalesce(h.unplanned_down_hours, 0) as unplanned_down_hours,
    coalesce(h.planned_down_hours, 0) as planned_down_hours,
    coalesce(h.operating_hours, 0) as operating_hours,
    coalesce(o.work_orders, 0) as work_orders,
    coalesce(o.failures, 0) as failures,
    coalesce(o.repeat_failures, 0) as repeat_failures,
    coalesce(o.failures_with_repair_time, 0) as failures_with_repair_time,
    coalesce(o.failure_repair_hours, 0) as failure_repair_hours,
    coalesce(o.failure_response_hours, 0) as failure_response_hours,
    coalesce(o.failure_wait_hours, 0) as failure_wait_hours,
    coalesce(o.failure_clock_hours, 0) as failure_clock_hours,
    coalesce(o.labour_hours, 0) as labour_hours,
    coalesce(o.reactive_labour_hours, 0) as reactive_labour_hours,
    coalesce(o.labour_cost, 0) as labour_cost,
    coalesce(o.parts_cost, 0) + coalesce(lp.parts_cost_without_order, 0) as parts_cost,
    coalesce(o.external_cost, 0) as external_cost,
    coalesce(o.labour_cost, 0) + coalesce(o.parts_cost, 0) + coalesce(lp.parts_cost_without_order, 0) + coalesce(o.external_cost, 0) as maintenance_cost,
    coalesce(o.downtime_cost, 0) as downtime_cost,
    case when coalesce(o.failures, 0) > 0 then h.operating_hours / o.failures end as mtbf_hours,
    case when coalesce(o.failures_with_repair_time, 0) > 0 then o.failure_repair_hours / o.failures_with_repair_time end as mttr_hours,
    case when coalesce(h.scheduled_hours, 0) > 0 then h.operating_hours / h.scheduled_hours end as availability
from keys as k
left join hours as h on h.asset_id = k.asset_id and h.month_start = k.month_start
left join orders as o on o.asset_id = k.asset_id and o.month_start = k.month_start
left join loose_parts as lp on lp.asset_id = k.asset_id and lp.month_start = k.month_start
