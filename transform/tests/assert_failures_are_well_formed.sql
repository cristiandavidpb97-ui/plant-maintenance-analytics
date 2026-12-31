-- A breakdown needs a machine stop, a report time and the emergency type; unplanned downtime belongs to breakdowns only.
select order_number
from {{ ref('fct_work_orders') }}
where (is_failure and (reported_at is null or not machine_stopped or order_type <> 'CORRECTIVO_EMERGENCIA'))
   or (not is_failure and unplanned_downtime_hours > 0)
   or (is_failure and planned_downtime_hours > 0)
