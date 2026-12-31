select plan_code, plan_name_es, plan_name_en, interval_days, tolerance_days
from {{ ref('ref_pm_plans') }}
