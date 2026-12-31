select shift_id, shift_name_es, shift_name_en, start_time, end_time, sort_order
from {{ ref('ref_shifts') }}
