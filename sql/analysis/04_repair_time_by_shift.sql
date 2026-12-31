-- 04 · ¿En qué turno se tarda más en atender y reparar una falla?
-- Question:  In which shift does it take longer to respond to and repair a breakdown?
-- Technique: medians and 90th percentiles (percentile_cont) next to the mean. Repair times are very skewed:
--            a few long jobs pull the mean far above what a typical repair takes.
-- Reading:   compare medians between shifts; the gap between mean and median shows how heavy the tail is.
select
    s.shift_name_es as shift_name,
    count(*) as failures,
    round(cast(percentile_cont(0.5) within group (order by w.response_hours * 60.0) as numeric(18, 4)), 0) as median_response_min,
    round(cast(percentile_cont(0.9) within group (order by w.response_hours * 60.0) as numeric(18, 4)), 0) as p90_response_min,
    round(cast(percentile_cont(0.5) within group (order by w.handson_hours) as numeric(18, 4)), 2) as median_handson_hours,
    round(cast(percentile_cont(0.5) within group (order by w.repair_hours) as numeric(18, 4)), 2) as median_repair_hours,
    round(cast(avg(w.repair_hours) as numeric(18, 4)), 2) as mean_repair_hours,
    round(cast(percentile_cont(0.9) within group (order by w.repair_hours) as numeric(18, 4)), 2) as p90_repair_hours
from marts.fct_work_orders as w
inner join marts.dim_shift as s on s.shift_id = w.shift_id
where w.is_failure
  and w.status = 'CERRADA'
group by s.shift_name_es, s.sort_order
order by s.sort_order;
