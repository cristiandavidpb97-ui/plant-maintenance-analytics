-- One row per calendar day of the period covered by the shift calendar.
with days as (
    select
        date_day,
        max(case when is_scheduled then 1 else 0 end) as has_production
    from {{ ref('stg_prod__shift_calendar') }}
    group by date_day
),

numbered as (
    select
        d.date_day,
        d.has_production,
        cast(extract(year from d.date_day) as integer) as year_number,
        cast(extract(quarter from d.date_day) as integer) as quarter_number,
        cast(extract(month from d.date_day) as integer) as month_number,
        cast(extract(isodow from d.date_day) as integer) as day_of_week,
        cast(extract(week from d.date_day) as integer) as iso_week
    from days as d
)

select
    n.date_day,
    n.year_number,
    n.quarter_number,
    n.month_number,
    case n.month_number
        when 1 then 'enero' when 2 then 'febrero' when 3 then 'marzo' when 4 then 'abril'
        when 5 then 'mayo' when 6 then 'junio' when 7 then 'julio' when 8 then 'agosto'
        when 9 then 'septiembre' when 10 then 'octubre' when 11 then 'noviembre' else 'diciembre'
    end as month_name_es,
    n.year_number * 100 + n.month_number as year_month,
    {{ month_start('n.date_day') }} as month_start,
    n.iso_week,
    cast(date_trunc('week', n.date_day) as date) as week_start,
    n.day_of_week,
    case n.day_of_week
        when 1 then 'lunes' when 2 then 'martes' when 3 then 'miércoles' when 4 then 'jueves'
        when 5 then 'viernes' when 6 then 'sábado' else 'domingo'
    end as day_name_es,
    (n.day_of_week = 7) as is_sunday,
    (h.date_day is not null) as is_holiday,
    h.holiday_name,
    (n.has_production = 1) as is_production_day
from numbered as n
left join {{ ref('stg_prod__holidays') }} as h on h.date_day = n.date_day
