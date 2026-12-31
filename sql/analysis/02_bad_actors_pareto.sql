-- 02 · ¿Qué máquinas concentran el costo de las fallas?
-- Question:  Which machines concentrate the cost of unreliability (maintenance cost + lost production)?
-- Technique: Pareto analysis with a running total (window function) and an ABC class.
-- Reading:   class A = the few machines that add up to 80 % of the cost. Start there.
with by_asset as (
    select
        a.asset_id,
        a.asset_name,
        a.criticality,
        sum(k.failures) as failures,
        sum(k.unplanned_down_hours) as unplanned_down_hours,
        sum(k.maintenance_cost) as maintenance_cost,
        sum(k.downtime_cost) as downtime_cost,
        sum(k.maintenance_cost + k.downtime_cost) as total_cost
    from marts.kpi_asset_month as k
    inner join marts.dim_asset as a on a.asset_id = k.asset_id
    where k.asset_id <> 'DESCONOCIDO'
    group by a.asset_id, a.asset_name, a.criticality
),

ranked as (
    select
        b.*,
        row_number() over (order by b.total_cost desc) as cost_rank,
        sum(b.total_cost) over (order by b.total_cost desc rows between unbounded preceding and current row) as running_cost,
        sum(b.total_cost) over () as plant_cost
    from by_asset as b
)

select
    cost_rank,
    asset_id,
    asset_name,
    criticality,
    failures,
    round(cast(unplanned_down_hours as numeric(18, 4)), 0) as unplanned_down_hours,
    round(cast(maintenance_cost / 1000000.0 as numeric(18, 4)), 1) as maintenance_cost_mcop,
    round(cast(downtime_cost / 1000000.0 as numeric(18, 4)), 1) as downtime_cost_mcop,
    round(cast(100.0 * total_cost / plant_cost as numeric(18, 4)), 1) as share_pct,
    round(cast(100.0 * running_cost / plant_cost as numeric(18, 4)), 1) as cumulative_pct,
    case
        when running_cost - total_cost < 0.80 * plant_cost then 'A'
        when running_cost - total_cost < 0.95 * plant_cost then 'B'
        else 'C'
    end as pareto_class
from ranked
order by cost_rank
limit 20;
