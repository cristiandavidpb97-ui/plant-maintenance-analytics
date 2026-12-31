-- Splits every downtime interval over the production shifts it touches (interval overlap join).
-- Only scheduled shifts count: a machine that is being repaired on a Sunday without production loses nothing.
-- One row per order and shift.
with intervals as (
    select * from {{ ref('int_downtime__intervals') }}
),

assets as (
    select a.asset_id, c.area_id, a.install_date, a.retire_date
    from {{ ref('stg_cmms__assets') }} as a
    inner join {{ ref('ref_asset_classes') }} as c on c.class_id = a.class_id
),

shifts as (
    select area_id, date_day, shift_id, shift_start, shift_end
    from {{ ref('stg_prod__shift_calendar') }}
    where is_scheduled
)

select
    i.order_number,
    i.asset_id,
    s.date_day,
    s.shift_id,
    i.downtime_type,
    {{ hours_between(
        'case when i.down_from > s.shift_start then i.down_from else s.shift_start end',
        'case when i.down_to < s.shift_end then i.down_to else s.shift_end end'
    ) }} as down_hours
from intervals as i
inner join assets as a on a.asset_id = i.asset_id
inner join shifts as s
    on s.area_id = a.area_id
    and s.shift_start < i.down_to
    and s.shift_end > i.down_from
    and s.date_day >= a.install_date
    and (a.retire_date is null or s.date_day <= a.retire_date)
