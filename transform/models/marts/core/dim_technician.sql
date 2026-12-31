select technician_id, technician_name, specialty, crew
from {{ ref('stg_cmms__technicians') }}

union all

select 'DESCONOCIDO', 'Técnico no identificado', 'ND', 'ND'

union all

select 'SIN_ASIGNAR', 'Sin asignar', 'ND', 'ND'
