-- Production stops, one row per stop.
-- R18: the stop log repeats some records (same stop id); the first one is kept.
with ranked as (
    select
        s.*,
        row_number() over (partition by s.stop_id order by s.source_row) as copy_number
    from {{ ref('stg_prod__stops') }} as s
)

select
    r.stop_id,
    coalesce(a.asset_id, 'DESCONOCIDO') as asset_id,
    r.started_at,
    r.ended_at,
    {{ hours_between('r.started_at', 'r.ended_at') }} as stop_hours,
    {{ production_date('r.started_at') }} as date_day,
    {{ shift_of('r.started_at') }} as shift_id,
    coalesce(c.cause_name, 'Otros') as cause_name,
    coalesce(c.cause_group, 'OTROS') as cause_group,
    coalesce(c.is_maintenance, false) as is_maintenance_cause
from ranked as r
left join {{ ref('stg_cmms__assets') }} as a on a.asset_id = r.asset_id
left join {{ ref('map_stop_cause') }} as c on c.label = r.cause_label
where r.copy_number = 1
