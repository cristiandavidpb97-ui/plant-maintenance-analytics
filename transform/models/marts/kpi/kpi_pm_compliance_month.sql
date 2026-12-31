-- Grain: one row per area, preventive plan and month in which the work was due.
-- Compliance = jobs done on time / jobs due (pending jobs are left out: they are not late yet).
select
    a.area_id,
    f.plan_code,
    {{ month_start('f.date_day') }} as month_start,
    count(*) as jobs_due,
    sum(case when f.outcome = 'A_TIEMPO' then 1 else 0 end) as jobs_on_time,
    sum(case when f.outcome = 'TARDE' then 1 else 0 end) as jobs_late,
    sum(case when f.outcome = 'OMITIDO' then 1 else 0 end) as jobs_skipped,
    sum(case when f.outcome = 'PENDIENTE' then 1 else 0 end) as jobs_pending,
    case
        when sum(case when f.outcome <> 'PENDIENTE' then 1 else 0 end) > 0
            then sum(case when f.outcome = 'A_TIEMPO' then 1.0 else 0.0 end) / sum(case when f.outcome <> 'PENDIENTE' then 1 else 0 end)
    end as compliance
from {{ ref('fct_pm_compliance') }} as f
inner join {{ ref('dim_asset') }} as a on a.asset_id = f.asset_id
group by a.area_id, f.plan_code, {{ month_start('f.date_day') }}
