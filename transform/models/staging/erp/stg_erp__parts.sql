select
    upper(trim(codigo)) as part_code,
    descripcion as part_description,
    substr(upper(trim(codigo)), 1, 3) as part_family,
    cast(costo_unitario_2024 as numeric(18, 2)) as unit_cost_2024,
    cast(dias_entrega as integer) as lead_time_days,
    (lower(importado) = 'true') as is_imported
from {{ source('erp', 'repuestos') }}
