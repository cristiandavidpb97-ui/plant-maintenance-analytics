-- One row per row of the three yearly exports, with typed columns and decoded labels.
-- Nothing is repaired here: this model only reads what each file says.
with unioned as (
    select * from {{ ref('base_cmms__ordenes_2024') }}
    union all
    select * from {{ ref('base_cmms__ordenes_2025') }}
    union all
    select * from {{ ref('base_cmms__ordenes_2026') }}
)

select
    u.order_number,
    u.asset_raw,
    ot.order_type as order_type_logged,
    pl.plan_code,
    u.priority,
    u.created_at,
    u.reported_at,
    u.scheduled_date,
    u.started_at_raw,
    u.finished_at_raw,
    st.status,
    coalesce(u.machine_stopped, false) as machine_stopped,
    cl.component_id as component_id_logged,
    fl.failure_mode_id as failure_mode_id_logged,
    u.description,
    {{ normalize_text('u.description') }} as description_norm,
    u.technician_raw,
    u.n_technicians,
    -- R13: labour hours come as '2,50', '2.50', '2h30', '150 min' or '2:30'
    case
        when u.labour_hours_raw ~ '^[0-9]+([.,][0-9]+)?$'
            then cast(replace(u.labour_hours_raw, ',', '.') as double precision)
        when u.labour_hours_raw ~ '^[0-9]+h[0-9]{2}$'
            then cast(split_part(u.labour_hours_raw, 'h', 1) as double precision)
                 + cast(split_part(u.labour_hours_raw, 'h', 2) as double precision) / 60.0
        when u.labour_hours_raw ~ '^[0-9]+ min$'
            then cast(replace(u.labour_hours_raw, ' min', '') as double precision) / 60.0
        when u.labour_hours_raw ~ '^[0-9]+:[0-9]{2}$'
            then cast(split_part(u.labour_hours_raw, ':', 1) as double precision)
                 + cast(split_part(u.labour_hours_raw, ':', 2) as double precision) / 60.0
    end as labour_hours,
    (u.labour_hours_raw is not null and not (u.labour_hours_raw ~ '^[0-9]+([.,][0-9]+)?$')) as is_labour_hours_reformatted,
    coalesce({{ parse_money('u.labour_cost_raw') }}, 0) as labour_cost,
    coalesce({{ parse_money('u.external_cost_raw') }}, 0) as external_cost,
    u.source_file,
    u.source_row
from unioned as u
left join {{ ref('map_order_type_label') }} as ot on ot.label = u.order_type_label
left join {{ ref('map_status_label') }} as st on st.label = u.status_label
left join {{ ref('map_plan_label') }} as pl on pl.label = u.plan_label
left join {{ ref('map_component_label') }} as cl on cl.label = u.component_label
left join {{ ref('map_failure_mode_label') }} as fl on fl.label = u.failure_mode_label
