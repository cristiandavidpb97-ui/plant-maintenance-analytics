-- R02: one row per work order.
-- The exports repeat some orders: exact copies and older snapshots (same order still open, no finish date).
-- The copy that is closed and has a finish date wins; among equals, the last one in the file.
with ranked as (
    select
        w.*,
        count(*) over (partition by w.order_number) as n_copies,
        row_number() over (
            partition by w.order_number
            order by
                case when w.status = 'CERRADA' then 0 else 1 end,
                case when w.finished_at_raw is not null then 0 else 1 end,
                w.source_file desc,
                w.source_row desc
        ) as copy_rank
    from {{ ref('stg_cmms__work_orders') }} as w
)

select
    order_number, asset_raw, order_type_logged, plan_code, priority, created_at, reported_at, scheduled_date,
    started_at_raw, finished_at_raw, status, machine_stopped, component_id_logged, failure_mode_id_logged,
    description, description_norm, technician_raw, n_technicians, labour_hours, is_labour_hours_reformatted,
    labour_cost, external_cost, source_file, source_row,
    n_copies
from ranked
where copy_rank = 1
