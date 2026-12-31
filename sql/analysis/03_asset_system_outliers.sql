-- 03 · ¿Qué máquina falla mucho más que sus gemelas en un sistema?
-- Question:  Which machine fails far more often than its twins in one system (hydraulic, electrical...)?
-- Technique: failure rate per 1,000 operating hours (exposure), a machine x system grid so machines with
--            zero failures still count, and window functions to compare each machine with the rest of its class.
-- Reading:   times_the_peers = 2.0 means twice the failure rate of the other machines of the class.
with exposure as (
    select asset_id, sum(operating_hours) as operating_hours
    from marts.fct_asset_shift
    group by asset_id
),

failures as (
    select w.asset_id, c.system_id, count(*) as failures
    from marts.fct_work_orders as w
    inner join marts.dim_component as c on c.component_id = w.component_id
    where w.is_failure
      and w.asset_id <> 'DESCONOCIDO'
      and c.system_id not in ('ND', 'NA')
    group by w.asset_id, c.system_id
),

systems_in_class as (
    select distinct a.class_id, f.system_id
    from failures as f
    inner join marts.dim_asset as a on a.asset_id = f.asset_id
),

grid as (
    select a.asset_id, a.class_id, s.system_id, e.operating_hours, coalesce(f.failures, 0) as failures
    from marts.dim_asset as a
    inner join systems_in_class as s on s.class_id = a.class_id
    inner join exposure as e on e.asset_id = a.asset_id
    left join failures as f on f.asset_id = a.asset_id and f.system_id = s.system_id
),

compared as (
    select
        g.*,
        count(*) over (partition by g.class_id, g.system_id) as machines_in_class,
        1000.0 * g.failures / g.operating_hours as rate_per_1000h,
        1000.0 * (sum(g.failures) over (partition by g.class_id, g.system_id) - g.failures)
            / nullif(sum(g.operating_hours) over (partition by g.class_id, g.system_id) - g.operating_hours, 0) as peers_rate_per_1000h
    from grid as g
)

select
    asset_id,
    system_id,
    failures,
    round(cast(rate_per_1000h as numeric(18, 4)), 2) as rate_per_1000h,
    round(cast(peers_rate_per_1000h as numeric(18, 4)), 2) as peers_rate_per_1000h,
    round(cast(rate_per_1000h / nullif(peers_rate_per_1000h, 0) as numeric(18, 4)), 2) as times_the_peers
from compared
where machines_in_class >= 3
  and failures >= 15
order by rate_per_1000h / nullif(peers_rate_per_1000h, 0) desc
limit 12;
