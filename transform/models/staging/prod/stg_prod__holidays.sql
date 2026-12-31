select
    {{ parse_iso_date('fecha') }} as date_day,
    nombre as holiday_name
from {{ source('prod', 'festivos') }}
