-- Grain: one row per production stop logged by the operators (all causes, not only maintenance).
select
    s.stop_id,
    s.asset_id,
    s.date_day,
    s.shift_id,
    s.started_at,
    s.ended_at,
    s.stop_hours,
    s.cause_name,
    s.cause_group,
    s.is_maintenance_cause,
    m.order_number as matched_order_number
from {{ ref('int_stops__cleaned') }} as s
left join {{ ref('int_stops__matched') }} as m on m.stop_id = s.stop_id
