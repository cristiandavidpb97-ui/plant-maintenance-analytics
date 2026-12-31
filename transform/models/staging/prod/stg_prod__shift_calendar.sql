-- One row per area, date and shift. The night shift (T3) belongs to the date on which it starts.
select
    trim(area) as area_id,
    {{ parse_iso_date('fecha') }} as date_day,
    trim(turno) as shift_id,
    {{ parse_iso_timestamp('inicio') }} as shift_start,
    {{ parse_iso_timestamp('fin') }} as shift_end,
    (lower(programado) = 'true') as is_scheduled
from {{ source('prod', 'calendario_turnos') }}
