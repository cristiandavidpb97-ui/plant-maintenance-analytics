-- 13 · ¿En qué se va la plata de mantenimiento en cada clase de máquina?
-- Question:  Where does the maintenance money go in each machine class?
-- Technique: cost per operating hour (comparable between classes of different size) and cost mix.
-- Reading:   a high reactive share means technicians spend their hours on breakdowns instead of planned work.
select
    a.class_name_es as machine_class,
    count(distinct a.asset_id) as machines,
    round(cast(sum(k.maintenance_cost) / 1000000.0 as numeric(18, 4)), 0) as maintenance_cost_mcop,
    round(cast(sum(k.downtime_cost) / 1000000.0 as numeric(18, 4)), 0) as downtime_cost_mcop,
    round(cast(sum(k.maintenance_cost) / sum(k.operating_hours) as numeric(18, 4)), 0) as maintenance_cop_per_operating_hour,
    round(cast(100.0 * sum(k.labour_cost) / sum(k.maintenance_cost) as numeric(18, 4)), 0) as labour_pct,
    round(cast(100.0 * sum(k.parts_cost) / sum(k.maintenance_cost) as numeric(18, 4)), 0) as parts_pct,
    round(cast(100.0 * sum(k.external_cost) / sum(k.maintenance_cost) as numeric(18, 4)), 0) as external_pct,
    round(cast(100.0 * sum(k.reactive_labour_hours) / sum(k.labour_hours) as numeric(18, 4)), 0) as reactive_labour_pct
from marts.kpi_asset_month as k
inner join marts.dim_asset as a on a.asset_id = k.asset_id
where k.asset_id <> 'DESCONOCIDO'
group by a.class_name_es
order by sum(k.maintenance_cost + k.downtime_cost) desc;
