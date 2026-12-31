-- Production stop log, typed. One row per line of the export.
select
    id_paro as stop_id,
    equipo as asset_raw,
    {{ normalize_asset_code('equipo') }} as asset_id,
    {{ parse_dmy_timestamp('inicio') }} as started_at,
    {{ parse_dmy_timestamp('fin') }} as ended_at,
    {{ normalize_text('causa') }} as cause_label,
    cast(_fila as integer) as source_row
from {{ source('prod', 'paros') }}
