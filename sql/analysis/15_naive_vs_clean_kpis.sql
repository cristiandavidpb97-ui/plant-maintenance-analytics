-- 15 · ¿Qué habrían dicho los indicadores sin limpiar los datos?
-- Question:  What would the indicators have said without the cleaning?
-- Technique: the same indicators computed twice, from the stacked exports as they are and from the cleaned model.
-- Reading:   a handful of mistyped years is enough to multiply the MTTR; that is why durations are checked first.
select
    metric_name,
    unit,
    round(cast(naive_value as numeric(18, 4)), 2) as naive_value,
    round(cast(clean_value as numeric(18, 4)), 2) as clean_value,
    round(cast(naive_error_pct as numeric(18, 4)), 1) as naive_error_pct
from marts.dq_kpi_impact
order by sort_order;
