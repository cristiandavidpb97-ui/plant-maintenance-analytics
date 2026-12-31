-- The monthly reporting table adds up to the shift-level fact table.
with monthly as (
    select sum(scheduled_hours) as scheduled_hours, sum(operating_hours) as operating_hours from {{ ref('kpi_asset_month') }}
),

shifts as (
    select sum(scheduled_hours) as scheduled_hours, sum(operating_hours) as operating_hours from {{ ref('fct_asset_shift') }}
)

select m.scheduled_hours, s.scheduled_hours as shift_scheduled_hours
from monthly as m
cross join shifts as s
where abs(m.scheduled_hours - s.scheduled_hours) > 0.001
   or abs(m.operating_hours - s.operating_hours) > 0.001
