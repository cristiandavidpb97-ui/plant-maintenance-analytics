-- Asset, technician, order type and dates brought to a consistent form. One row per work order.
with orders as (
    select * from {{ ref('int_work_orders__deduplicated') }}
),

resolved as (
    select
        o.*,
        -- R03 to R05: the asset is typed by hand ('ph07', 'PH 7', 'PRENSA HIDRAULICA 07', 'N/A')
        coalesce(a.asset_id, al.asset_id, 'DESCONOCIDO') as asset_id,
        case
            when a.asset_id is not null and o.asset_raw = a.asset_id then 'EXACTO'
            when a.asset_id is not null then 'FORMATO'
            when al.asset_id is not null then 'ALIAS'
            else 'NO_RESUELTO'
        end as asset_match,
        -- R12: technician names come in several spellings
        coalesce(ta.technician_id, case when o.technician_raw is null then 'SIN_ASIGNAR' else 'DESCONOCIDO' end) as technician_id,
        (ta.technician_id is not null and o.technician_raw <> t.technician_name) as is_technician_alias,
        -- R11: a "preventive" order without a plan and with a report date is a breakdown filed under the wrong type
        case
            when o.order_type_logged = 'PREVENTIVO' and o.plan_code is null and o.reported_at is not null
                then case when o.machine_stopped and o.priority <= 2 then 'CORRECTIVO_EMERGENCIA' else 'CORRECTIVO' end
            else o.order_type_logged
        end as order_type,
        -- R06: start and finish typed in each other's field
        (o.started_at_raw is not null and o.finished_at_raw is not null and o.finished_at_raw < o.started_at_raw) as is_dates_swapped,
        case when o.finished_at_raw < o.started_at_raw then o.finished_at_raw else o.started_at_raw end as started_at,
        case when o.finished_at_raw < o.started_at_raw then o.started_at_raw else o.finished_at_raw end as finished_at_unswapped
    from orders as o
    left join {{ ref('stg_cmms__assets') }} as a on a.asset_id = {{ normalize_asset_code('o.asset_raw') }}
    left join {{ ref('map_asset_alias') }} as al on al.alias = {{ normalize_text('o.asset_raw') }}
    left join {{ ref('map_technician_alias') }} as ta on ta.alias = {{ normalize_text('o.technician_raw') }}
    left join {{ ref('stg_cmms__technicians') }} as t on t.technician_id = ta.technician_id
),

year_checked as (
    select
        r.*,
        -- R07: a job that seems to last more than {{ var('wrong_year_threshold_days') }} days and still makes sense
        -- one year earlier has a mistyped year in the finish date
        (
            r.finished_at_unswapped is not null and r.started_at is not null
            and {{ hours_between('r.started_at', 'r.finished_at_unswapped') }} > {{ var('wrong_year_threshold_days') }} * 24
            and r.finished_at_unswapped - interval '1 year' >= r.started_at
        ) as is_finish_year_fixed
    from resolved as r
)

select
    order_number,
    asset_id,
    asset_raw,
    asset_match,
    order_type,
    order_type_logged,
    (order_type <> order_type_logged) as is_type_reclassified,
    plan_code,
    priority,
    status,
    machine_stopped,
    technician_id,
    is_technician_alias,
    n_technicians,
    created_at,
    reported_at,
    scheduled_date,
    started_at,
    case when is_finish_year_fixed then finished_at_unswapped - interval '1 year' else finished_at_unswapped end as finished_at_fixed,
    is_dates_swapped,
    is_finish_year_fixed,
    component_id_logged,
    failure_mode_id_logged,
    description,
    description_norm,
    labour_hours,
    is_labour_hours_reformatted,
    labour_cost,
    external_cost,
    n_copies,
    source_file,
    source_row
from year_checked
