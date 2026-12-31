select order_type, order_type_name_es, order_type_name_en, work_group, is_corrective, is_planned, sort_order
from {{ ref('ref_order_types') }}
