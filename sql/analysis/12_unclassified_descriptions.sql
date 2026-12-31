-- 12 · ¿Qué escriben los técnicos en las órdenes que no se pudieron clasificar?
-- Question:  What do technicians write in the corrective orders that could not be classified?
-- Technique: profiling the leftovers. This is how the keyword dictionary grows: read what did not match,
--            add the words that carry information, send the generic texts back to the supervisors.
--            Accents are removed first so the same text typed two ways is counted once.
-- Reading:   texts such as "se repara falla" cannot be classified by anyone; that is a data-entry problem.
select
    upper(translate(w.description, 'áéíóúÁÉÍÓÚñÑ', 'aeiouAEIOUnN')) as description,
    count(*) as orders,
    sum(case when w.is_failure then 1 else 0 end) as breakdowns,
    round(cast(sum(w.unplanned_downtime_hours) as numeric(18, 4)), 0) as production_hours_lost,
    round(cast(sum(w.maintenance_cost) / 1000000.0 as numeric(18, 4)), 1) as maintenance_cost_mcop
from marts.fct_work_orders as w
where w.is_corrective
  and w.component_id = 'SIN_CLASIFICAR'
group by upper(translate(w.description, 'áéíóúÁÉÍÓÚñÑ', 'aeiouAEIOUnN'))
order by count(*) desc, upper(translate(w.description, 'áéíóúÁÉÍÓÚñÑ', 'aeiouAEIOUnN'))
limit 12;
