-- Work orders of 2024 (old CMMS layout) brought to the common column set.
-- R01: the export ends with a footer row ("Total registros: 6164"); only real order numbers pass.
with source as (
    select * from {{ source('cmms', 'ordenes_2024') }}
    where n_orden ~ '^OT-[0-9]{4}-[0-9]{6}$'
)

select
    n_orden as order_number,
    equipo as asset_raw,
    {{ normalize_text('tipo_de_mantenimiento') }} as order_type_label,
    {{ normalize_text('plan') }} as plan_label,
    case when prioridad ~ '^[1-4].*$' then cast(substr(prioridad, 1, 1) as integer) end as priority,   -- '4 - Baja'
    {{ parse_dmy_timestamp('fecha_creacion') }} as created_at,
    {{ parse_dmy_timestamp('fecha_de_reporte') }} as reported_at,
    {{ parse_dmy_date('fecha_programada') }} as scheduled_date,
    {{ parse_dmy_timestamp('fecha_inicio') }} as started_at_raw,
    {{ parse_dmy_timestamp('fecha_fin') }} as finished_at_raw,
    {{ normalize_text('estado') }} as status_label,
    case upper(trim(paro_maquina)) when 'SI' then true when 'NO' then false end as machine_stopped,
    {{ normalize_text('componente') }} as component_label,        -- this layout stores names, the new one stores codes
    {{ normalize_text('causa_de_falla') }} as failure_mode_label,
    descripcion_del_trabajo as description,
    tecnico_responsable as technician_raw,
    case when no_tecnicos ~ '^[0-9]+$' then cast(no_tecnicos as integer) end as n_technicians,
    trim(horas_hombre) as labour_hours_raw,
    costo_mano_de_obra as labour_cost_raw,
    costo_servicios_externos as external_cost_raw,
    cast(null as varchar) as shift_label,
    _archivo as source_file,
    cast(_fila as integer) as source_row
from source
