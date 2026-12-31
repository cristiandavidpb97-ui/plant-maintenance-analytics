-- Spare-part issues and returns, typed. One row per line of the warehouse export.
select
    cast(_fila as integer) as source_row,
    {{ parse_iso_date('fecha') }} as issue_date,
    nullif(trim(orden), '') as order_number_raw,
    {{ normalize_order_number('orden') }} as order_number,            -- R16
    upper(replace(trim(codigo), ' ', '-')) as part_code,
    cast(replace(cantidad, ',', '.') as double precision) as quantity,
    {{ parse_money('costo_unitario') }} as unit_cost,
    bodega as warehouse
from {{ source('erp', 'consumo_repuestos') }}
