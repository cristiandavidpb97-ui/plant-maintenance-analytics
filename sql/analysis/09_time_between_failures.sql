-- 09 · ¿Cada cuánto falla una máquina de cada clase?
-- Question:  How long does a machine of each class run between two breakdowns?
-- Technique: LAG() per machine to get the previous breakdown, then percentiles by class.
--            Calendar days are used here; MTBF in operating hours is in query 01.
-- Reading:   p10 is the bad week, p90 the good run. A wide gap between them means failures arrive in bursts.
with sequenced as (
    select
        w.asset_id,
        w.reported_at,
        lag(w.reported_at) over (partition by w.asset_id order by w.reported_at) as previous_reported_at
    from marts.fct_work_orders as w
    where w.is_failure
      and w.asset_id <> 'DESCONOCIDO'
),

gaps as (
    select
        asset_id,
        extract(epoch from (reported_at - previous_reported_at)) / 86400.0 as days_between
    from sequenced
    where previous_reported_at is not null
)

select
    a.class_name_es as machine_class,
    count(distinct g.asset_id) as machines,
    count(*) as intervals,
    round(cast(percentile_cont(0.1) within group (order by g.days_between) as numeric(18, 4)), 1) as p10_days,
    round(cast(percentile_cont(0.5) within group (order by g.days_between) as numeric(18, 4)), 1) as median_days,
    round(cast(avg(g.days_between) as numeric(18, 4)), 1) as mean_days,
    round(cast(percentile_cont(0.9) within group (order by g.days_between) as numeric(18, 4)), 1) as p90_days
from gaps as g
inner join marts.dim_asset as a on a.asset_id = g.asset_id
group by a.class_name_es
order by percentile_cont(0.5) within group (order by g.days_between);
