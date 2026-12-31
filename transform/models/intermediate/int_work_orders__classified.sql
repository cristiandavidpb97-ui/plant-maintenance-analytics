-- R09 and R10: component and failure mode of every corrective order.
-- When the technician left the field empty, the free-text description is searched for the keywords of
-- the mapping tables; the longest keyword found wins. The inferred value is computed for every corrective
-- order, also when the field is filled in, so the dictionary can be checked against the recorded values.
with orders as (
    select
        o.*,
        (o.order_type in ('CORRECTIVO_EMERGENCIA', 'CORRECTIVO', 'CORRECTIVO_PROGRAMADO')) as is_corrective
    from {{ ref('int_work_orders__standardized') }} as o
),

component_hits as (
    select order_number, component_id
    from (
        select
            o.order_number,
            k.component_id,
            row_number() over (partition by o.order_number order by k.priority desc, k.keyword) as hit_rank
        from orders as o
        inner join {{ ref('map_component_keyword') }} as k on strpos(o.description_norm, k.keyword) > 0
        where o.is_corrective
    ) as hits
    where hit_rank = 1
),

failure_hits as (
    select order_number, failure_mode_id
    from (
        select
            o.order_number,
            k.failure_mode_id,
            row_number() over (partition by o.order_number order by k.priority desc, k.keyword) as hit_rank
        from orders as o
        inner join {{ ref('map_failure_keyword') }} as k on strpos(o.description_norm, k.keyword) > 0
        where o.is_corrective
    ) as hits
    where hit_rank = 1
)

select
    o.*,
    case
        when not o.is_corrective then 'NO_APLICA'
        else coalesce(o.component_id_logged, ch.component_id, 'SIN_CLASIFICAR')
    end as component_id,
    case
        when not o.is_corrective then 'NO_APLICA'
        when o.component_id_logged is not null then 'REGISTRADO'
        when ch.component_id is not null then 'INFERIDO'
        else 'SIN_CLASIFICAR'
    end as component_source,
    ch.component_id as component_id_inferred,
    case
        when not o.is_corrective then 'NO_APLICA'
        else coalesce(o.failure_mode_id_logged, fh.failure_mode_id, 'SIN_CLASIFICAR')
    end as failure_mode_id,
    case
        when not o.is_corrective then 'NO_APLICA'
        when o.failure_mode_id_logged is not null then 'REGISTRADO'
        when fh.failure_mode_id is not null then 'INFERIDO'
        else 'SIN_CLASIFICAR'
    end as failure_mode_source,
    fh.failure_mode_id as failure_mode_id_inferred
from orders as o
left join component_hits as ch on ch.order_number = o.order_number
left join failure_hits as fh on fh.order_number = o.order_number
