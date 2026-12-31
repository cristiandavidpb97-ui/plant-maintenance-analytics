-- 05 · ¿Qué pasa con las fallas cuando se deja de cumplir el preventivo?
-- Question:  What happens to breakdowns when preventive maintenance is not done on time?
-- Technique: two monthly series joined by area, with the compliance of the two previous months (window frame)
--            because the effect of a skipped preventive shows up weeks later (leading vs lagging indicator).
-- Reading:   look at the months after compliance drops. Change the area in the last WHERE to see another one.
with pm as (
    select
        area_id,
        month_start,
        sum(jobs_on_time) as jobs_on_time,
        sum(jobs_due - jobs_pending) as jobs_due
    from marts.kpi_pm_compliance_month
    where plan_code in ('MENS', 'TRIM')
    group by area_id, month_start
),

failures as (
    select
        a.area_id,
        k.month_start,
        sum(k.failures) as failures,
        sum(k.operating_hours) as operating_hours
    from marts.kpi_asset_month as k
    inner join marts.dim_asset as a on a.asset_id = k.asset_id
    where k.asset_id <> 'DESCONOCIDO'
    group by a.area_id, k.month_start
),

joined as (
    select
        f.area_id,
        f.month_start,
        f.failures,
        100.0 * p.jobs_on_time / nullif(p.jobs_due, 0) as pm_compliance_pct,
        1000.0 * f.failures / nullif(f.operating_hours, 0) as failures_per_1000h
    from failures as f
    left join pm as p on p.area_id = f.area_id and p.month_start = f.month_start
)

select
    area_id,
    month_start,
    failures,
    round(cast(pm_compliance_pct as numeric(18, 4)), 0) as pm_compliance_pct,
    round(cast(avg(pm_compliance_pct) over (partition by area_id order by month_start rows between 2 preceding and 1 preceding) as numeric(18, 4)), 0) as pm_compliance_prev_2m_pct,
    round(cast(failures_per_1000h as numeric(18, 4)), 2) as failures_per_1000h,
    round(cast(100.0 * (failures_per_1000h / avg(failures_per_1000h) over (partition by area_id) - 1) as numeric(18, 4)), 0) as vs_area_average_pct
from joined
where area_id = 'INY'
order by month_start;
