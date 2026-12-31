select failure_mode_id, failure_mode_name_es, failure_mode_name_en
from {{ ref('ref_failure_modes') }}

union all

select 'SIN_CLASIFICAR', 'Sin clasificar', 'Unclassified'

union all

select 'NO_APLICA', 'No aplica', 'Not applicable'
