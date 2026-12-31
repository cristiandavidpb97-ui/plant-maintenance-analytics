select part_code, part_description, part_family, unit_cost_2024, lead_time_days, is_imported
from {{ ref('stg_erp__parts') }}
