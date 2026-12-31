-- Grain: one row per preventive job that was due (one work order of a preventive plan).
--   A_TIEMPO  done within the tolerance of its plan      TARDE     done after the tolerance
--   OMITIDO   cancelled, never done                      PENDIENTE not done yet at the export date
select
    o.order_number,
    o.asset_id,
    o.plan_code,
    o.scheduled_date as date_day,
    cast(o.started_at as date) as executed_date,
    cast(o.started_at as date) - o.scheduled_date as days_late,
    case
        when o.status = 'CANCELADA' then 'OMITIDO'
        when o.started_at is null then 'PENDIENTE'
        when cast(o.started_at as date) - o.scheduled_date <= p.tolerance_days then 'A_TIEMPO'
        else 'TARDE'
    end as outcome
from {{ ref('int_work_orders__cleaned') }} as o
inner join {{ ref('ref_pm_plans') }} as p on p.plan_code = o.plan_code
where o.order_type = 'PREVENTIVO'
  and o.scheduled_date is not null
