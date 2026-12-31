-- Grain: one row per machine and component with corrective work. The table behind the Pareto and bad-actor views.
select
    asset_id,
    component_id,
    count(*) as corrective_orders,
    sum(case when is_failure then 1 else 0 end) as failures,
    sum(case when is_failure and is_repeat_failure then 1 else 0 end) as repeat_failures,
    sum(unplanned_downtime_hours) as unplanned_downtime_hours,
    sum(case when is_failure then repair_hours else 0 end) as failure_repair_hours,
    sum(case when is_failure then wait_hours else 0 end) as failure_wait_hours,
    sum(maintenance_cost) as maintenance_cost,
    sum(downtime_cost) as downtime_cost,
    sum(maintenance_cost) + sum(downtime_cost) as total_cost,
    min(date_day) as first_date,
    max(date_day) as last_date
from {{ ref('fct_work_orders') }}
where is_corrective
  and status <> 'CANCELADA'
group by asset_id, component_id
