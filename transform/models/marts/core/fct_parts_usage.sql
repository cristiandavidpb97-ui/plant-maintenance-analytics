-- Grain: one row per work order and spare part (net of returns). Issues without a valid order keep one row per line.
select
    usage_id,
    order_number,
    order_match,
    asset_id,
    part_code,
    issue_date as date_day,
    quantity,
    unit_cost,
    line_cost
from {{ ref('int_parts_issues__cleaned') }}
