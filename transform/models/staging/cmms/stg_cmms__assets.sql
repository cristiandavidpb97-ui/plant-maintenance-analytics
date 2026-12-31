-- Asset register: one row per asset code.
-- R20: the spreadsheet has repeated machines (typed again in lower case); the first row of each code is kept.
with source as (
    select
        upper(trim(codigo)) as asset_id,
        nombre_del_equipo as asset_name,
        linea as line,
        fabricante as manufacturer,
        modelo as model,
        {{ parse_dmy_date('fecha_de_instalacion') }} as install_date,
        {{ parse_dmy_date('fecha_de_baja') }} as retire_date,
        coalesce(nullif(upper(trim(criticidad)), ''), 'ND') as criticality,
        {{ parse_money('costo_hora_de_paro') }} as downtime_cost_per_hour,
        cast(_fila as integer) as source_row,
        row_number() over (partition by upper(trim(codigo)) order by cast(_fila as integer)) as copy_number
    from {{ source('cmms', 'equipos') }}
)

select
    asset_id,
    asset_name,
    substr(asset_id, 1, 2) as class_id,
    line,
    manufacturer,
    model,
    install_date,
    retire_date,
    criticality,
    downtime_cost_per_hour,
    source_row
from source
where copy_number = 1
