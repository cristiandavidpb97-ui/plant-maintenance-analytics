-- 08 · ¿Qué componentes vuelven a fallar a los pocos días de reparados?
-- Question:  Which components fail again a few days after being repaired?
-- Technique: LAG() over machine and component gives the previous repair; the fact table stores the result
--            as is_repeat_failure (same component, same machine, within 7 days).
-- Reading:   a high repeat share means the repair treats the symptom, not the cause (or the spare part is poor).
select
    c.component_name_es as component,
    c.system_id,
    count(*) as failures,
    sum(case when w.is_repeat_failure then 1 else 0 end) as repeat_failures,
    round(cast(100.0 * sum(case when w.is_repeat_failure then 1 else 0 end) / count(*) as numeric(18, 4)), 1) as repeat_pct,
    round(cast(percentile_cont(0.5) within group (order by w.days_since_same_failure) as numeric(18, 4)), 0) as median_days_between
from marts.fct_work_orders as w
inner join marts.dim_component as c on c.component_id = w.component_id
where w.is_failure
  and c.system_id not in ('ND', 'NA')
group by c.component_name_es, c.system_id
having count(*) >= 40
order by 100.0 * sum(case when w.is_repeat_failure then 1 else 0 end) / count(*) desc
limit 12;
