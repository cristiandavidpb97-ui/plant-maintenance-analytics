-- One row per component, plus two technical rows so every work order points to a row.
select component_id, component_name_es, component_name_en, system_id, system_name_es, system_name_en, specialty
from {{ ref('ref_components') }}

union all

select 'SIN_CLASIFICAR', 'Sin clasificar', 'Unclassified', 'ND', 'Sin clasificar', 'Unclassified', 'ND'

union all

select 'NO_APLICA', 'No aplica', 'Not applicable', 'NA', 'No aplica', 'Not applicable', 'NA'
