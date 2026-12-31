-- One row per machine, plus one row for work that could not be linked to a machine.
select
    a.asset_id,
    a.asset_name,
    a.class_id,
    c.class_name_es,
    c.class_name_en,
    c.area_id,
    ar.area_name_es,
    ar.area_name_en,
    a.line,
    a.manufacturer,
    a.model,
    a.install_date,
    a.retire_date,
    (a.retire_date is null) as is_active,
    a.criticality,
    a.downtime_cost_per_hour
from {{ ref('stg_cmms__assets') }} as a
inner join {{ ref('ref_asset_classes') }} as c on c.class_id = a.class_id
inner join {{ ref('ref_areas') }} as ar on ar.area_id = c.area_id

union all

select
    'DESCONOCIDO' as asset_id,
    'Equipo no identificado' as asset_name,
    'ND' as class_id,
    'Sin clase' as class_name_es,
    'No class' as class_name_en,
    'ND' as area_id,
    'Sin área' as area_name_es,
    'No area' as area_name_en,
    cast(null as varchar) as line,
    cast(null as varchar) as manufacturer,
    cast(null as varchar) as model,
    cast(null as date) as install_date,
    cast(null as date) as retire_date,
    false as is_active,
    'ND' as criticality,
    cast(0 as numeric(18, 2)) as downtime_cost_per_hour
