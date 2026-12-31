-- One row per data-quality rule: how many rows it looked at, how many needed a repair, how many were
-- repaired and how many stay unresolved. The rule catalogue (names and actions) is the seed ref_dq_rules.
with staged as (
    select * from {{ ref('stg_cmms__work_orders') }}
),

cleaned as (
    select * from {{ ref('int_work_orders__cleaned') }}
),

raw_orders as (
    select n_orden as order_number from {{ source('cmms', 'ordenes_2024') }}
    union all
    select orden as order_number from {{ source('cmms', 'ordenes_2025') }}
    union all
    select orden as order_number from {{ source('cmms', 'ordenes_2026') }}
),

part_lines as (
    select * from {{ ref('stg_erp__parts_issues') }}
),

part_copies as (
    select count(*) as n_lines, count(distinct order_number || '|' || part_code || '|' || cast(issue_date as varchar) || '|' || cast(quantity as varchar)) as n_distinct
    from part_lines
    where order_number is not null
),

usage as (
    select * from {{ ref('fct_parts_usage') }}
),

stops as (
    select * from {{ ref('fct_production_stops') }}
),

results as (
    select 'R01' as rule_id, count(*) as rows_checked,
           sum(case when order_number ~ '^OT-[0-9]{4}-[0-9]{6}$' then 0 else 1 end) as rows_affected,
           sum(case when order_number ~ '^OT-[0-9]{4}-[0-9]{6}$' then 0 else 1 end) as rows_fixed
    from raw_orders
    union all
    select 'R02', (select count(*) from staged), sum(n_copies - 1), sum(n_copies - 1) from cleaned
    union all
    select 'R03', count(*), sum(case when asset_match = 'FORMATO' then 1 else 0 end), sum(case when asset_match = 'FORMATO' then 1 else 0 end) from cleaned
    union all
    select 'R04', count(*), sum(case when asset_match = 'ALIAS' then 1 else 0 end), sum(case when asset_match = 'ALIAS' then 1 else 0 end) from cleaned
    union all
    select 'R05', count(*), sum(case when asset_match = 'NO_RESUELTO' then 1 else 0 end), 0 from cleaned
    union all
    select 'R06', count(*), sum(case when is_dates_swapped then 1 else 0 end), sum(case when is_dates_swapped then 1 else 0 end) from cleaned
    union all
    select 'R07', count(*), sum(case when is_finish_year_fixed then 1 else 0 end), sum(case when is_finish_year_fixed then 1 else 0 end) from cleaned
    union all
    select 'R08', sum(case when status = 'CERRADA' then 1 else 0 end),
           sum(case when status = 'CERRADA' and finish_source <> 'REGISTRADO' then 1 else 0 end),
           sum(case when status = 'CERRADA' and is_finish_imputed then 1 else 0 end)
    from cleaned
    union all
    select 'R09', sum(case when is_corrective then 1 else 0 end),
           sum(case when is_corrective and component_source <> 'REGISTRADO' then 1 else 0 end),
           sum(case when component_source = 'INFERIDO' then 1 else 0 end)
    from cleaned
    union all
    select 'R10', sum(case when is_corrective then 1 else 0 end),
           sum(case when is_corrective and failure_mode_source <> 'REGISTRADO' then 1 else 0 end),
           sum(case when failure_mode_source = 'INFERIDO' then 1 else 0 end)
    from cleaned
    union all
    select 'R11', count(*), sum(case when is_type_reclassified then 1 else 0 end), sum(case when is_type_reclassified then 1 else 0 end) from cleaned
    union all
    select 'R12', sum(case when technician_id <> 'SIN_ASIGNAR' then 1 else 0 end),
           sum(case when is_technician_alias or technician_id = 'DESCONOCIDO' then 1 else 0 end),
           sum(case when is_technician_alias then 1 else 0 end)
    from cleaned
    union all
    select 'R13', count(*), sum(case when is_labour_hours_reformatted then 1 else 0 end),
           sum(case when is_labour_hours_reformatted and labour_hours is not null then 1 else 0 end)
    from cleaned
    union all
    select 'R14', (select count(*) from part_lines), n_lines - n_distinct, n_lines - n_distinct from part_copies
    union all
    select 'R15', count(*), sum(case when quantity < 0 then 1 else 0 end), sum(case when quantity < 0 and order_number is not null then 1 else 0 end) from part_lines
    union all
    select 'R16', count(*), sum(case when order_number_raw is not null and (order_number is null or order_number <> order_number_raw) then 1 else 0 end),
           sum(case when order_number is not null and order_number <> order_number_raw then 1 else 0 end)
    from part_lines
    union all
    select 'R17', count(*), sum(case when order_match <> 'OK' then 1 else 0 end), 0 from usage
    union all
    select 'R18', (select count(*) from {{ ref('stg_prod__stops') }}), (select count(*) from {{ ref('stg_prod__stops') }}) - count(*),
           (select count(*) from {{ ref('stg_prod__stops') }}) - count(*)
    from stops
    union all
    select 'R19', sum(case when is_maintenance_cause then 1 else 0 end),
           sum(case when is_maintenance_cause and matched_order_number is null then 1 else 0 end), 0
    from stops
    union all
    select 'R20', (select count(*) from {{ source('cmms', 'equipos') }}),
           (select count(*) from {{ source('cmms', 'equipos') }}) - count(*) + sum(case when criticality = 'ND' then 1 else 0 end),
           (select count(*) from {{ source('cmms', 'equipos') }}) - count(*)
    from {{ ref('stg_cmms__assets') }}
    union all
    select 'R21', count(*), sum(case when m.order_number is null then 1 else 0 end), 0
    from (select distinct order_number from {{ ref('int_downtime__by_shift') }} where down_hours > 0) as d
    left join {{ ref('int_stops__matched') }} as m on m.order_number = d.order_number
)

select
    r.rule_id,
    d.source_name,
    d.rule_name,
    d.action_taken,
    cast(r.rows_checked as integer) as rows_checked,
    cast(r.rows_affected as integer) as rows_affected,
    cast(r.rows_fixed as integer) as rows_fixed,
    cast(r.rows_affected - r.rows_fixed as integer) as rows_unresolved,
    case when r.rows_checked > 0 then 1.0 * r.rows_affected / r.rows_checked end as share_affected
from results as r
inner join {{ ref('ref_dq_rules') }} as d on d.rule_id = r.rule_id
