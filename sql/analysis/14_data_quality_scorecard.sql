-- 14 · ¿Qué tan sucios venían los datos y qué se pudo reparar?
-- Question:  How dirty were the exports and how much could be repaired?
-- Technique: one row per rule, counted by the pipeline itself (the flags live in the cleaned tables).
-- Reading:   rows_unresolved is what still needs a person: the list to take to the maintenance planner.
select
    rule_id,
    source_name,
    rule_name,
    rows_checked,
    rows_affected,
    round(cast(100.0 * share_affected as numeric(18, 4)), 2) as affected_pct,
    rows_fixed,
    rows_unresolved
from marts.dq_rule_results
order by rule_id;
