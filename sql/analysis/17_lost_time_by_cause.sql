-- 17 · ¿Cuánto del tiempo perdido en producción es de mantenimiento?
-- Question:  How much of the production time lost belongs to maintenance?
-- Technique: share of a total with a window function over the grouped result.
-- Reading:   maintenance is rarely the biggest loss; changeovers usually are. Knowing the split keeps the
--            discussion about availability honest.
select
    cause_group,
    cause_name,
    count(*) as stops,
    round(cast(sum(stop_hours) as numeric(18, 4)), 0) as stop_hours,
    round(cast(100.0 * sum(stop_hours) / sum(sum(stop_hours)) over () as numeric(18, 4)), 1) as share_of_hours_pct,
    round(cast(60.0 * avg(stop_hours) as numeric(18, 4)), 0) as mean_minutes_per_stop
from marts.fct_production_stops
group by cause_group, cause_name
order by sum(stop_hours) desc;
