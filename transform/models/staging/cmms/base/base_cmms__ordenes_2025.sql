-- Work orders of 2025 (new CMMS layout) brought to the common column set.
with source as (
    select * from {{ source('cmms', 'ordenes_2025') }}
    where orden ~ '^OT-[0-9]{4}-[0-9]{6}$'
)

select
    orden as order_number,
    activo as asset_raw,
    {{ normalize_text('tipo') }} as order_type_label,
    {{ normalize_text('plan') }} as plan_label,
    case when prioridad ~ '^[1-4]$' then cast(prioridad as integer) end as priority,
    {{ parse_iso_timestamp('creada') }} as created_at,
    {{ parse_iso_timestamp('reportada') }} as reported_at,
    {{ parse_iso_date('programada') }} as scheduled_date,
    {{ parse_iso_timestamp('inicio') }} as started_at_raw,
    {{ parse_iso_timestamp('fin') }} as finished_at_raw,
    {{ normalize_text('estado') }} as status_label,
    case lower(trim(paro_maquina)) when '1' then true when 'true' then true when '0' then false when 'false' then false end as machine_stopped,
    {{ normalize_text('componente') }} as component_label,
    {{ normalize_text('modo_falla') }} as failure_mode_label,
    descripcion as description,
    tecnico as technician_raw,
    case when num_tecnicos ~ '^[0-9]+$' then cast(num_tecnicos as integer) end as n_technicians,
    trim(horas_hombre) as labour_hours_raw,
    costo_mo as labour_cost_raw,
    costo_externo as external_cost_raw,
    cast(null as varchar) as shift_label,
    _archivo as source_file,
    cast(_fila as integer) as source_row
from source
