-- 01 · ¿Cómo se mueven los indicadores de la planta mes a mes?
-- Question:  How do MTBF, MTTR and availability move month by month?
-- Technique: ratio of sums (never an average of ratios) and a 3-month moving window.
-- Reading:   mtbf_3m_hours smooths the monthly noise; a falling line means machines fail more often.
with monthly as (
    select
        month_start,
        sum(scheduled_hours) as scheduled_hours,
        sum(operating_hours) as operating_hours,
        sum(unplanned_down_hours) as unplanned_down_hours,
        sum(failures) as failures,
        sum(failure_repair_hours) as repair_hours,
        sum(failures_with_repair_time) as repaired_failures
    from marts.kpi_asset_month
    group by month_start
)

select
    month_start,
    failures,
    round(cast(operating_hours / nullif(failures, 0) as numeric(18, 4)), 1) as mtbf_hours,
    round(cast(repair_hours / nullif(repaired_failures, 0) as numeric(18, 4)), 2) as mttr_hours,
    round(cast(100.0 * operating_hours / scheduled_hours as numeric(18, 4)), 2) as availability_pct,
    round(cast(unplanned_down_hours as numeric(18, 4)), 0) as unplanned_down_hours,
    round(cast(sum(operating_hours) over last_3_months / nullif(sum(failures) over last_3_months, 0) as numeric(18, 4)), 1) as mtbf_3m_hours
from monthly
window last_3_months as (order by month_start rows between 2 preceding and current row)
order by month_start;
