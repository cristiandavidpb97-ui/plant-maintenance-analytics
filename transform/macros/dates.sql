{#- Dates arrive as text in two layouts. Each parser checks the layout first, so a malformed value
    becomes NULL (and is counted by the data-quality models) instead of stopping the run.
    Parsing text into timestamps is the one place where DuckDB and PostgreSQL need different functions. -#}

{% macro parse_dmy_timestamp(expr) -%}
    {{ return(adapter.dispatch('parse_dmy_timestamp')(expr)) }}
{%- endmacro %}

{% macro default__parse_dmy_timestamp(expr) -%}
case when {{ expr }} ~ '^[0-9]{2}/[0-9]{2}/[0-9]{4} [0-9]{2}:[0-9]{2}$'
     then cast(to_timestamp({{ expr }}, 'DD/MM/YYYY HH24:MI') as timestamp) end
{%- endmacro %}

{% macro duckdb__parse_dmy_timestamp(expr) -%}
case when {{ expr }} ~ '^[0-9]{2}/[0-9]{2}/[0-9]{4} [0-9]{2}:[0-9]{2}$'
     then strptime({{ expr }}, '%d/%m/%Y %H:%M') end
{%- endmacro %}

{% macro parse_dmy_date(expr) -%}
    {{ return(adapter.dispatch('parse_dmy_date')(expr)) }}
{%- endmacro %}

{% macro default__parse_dmy_date(expr) -%}
case when {{ expr }} ~ '^[0-9]{2}/[0-9]{2}/[0-9]{4}$' then to_date({{ expr }}, 'DD/MM/YYYY') end
{%- endmacro %}

{% macro duckdb__parse_dmy_date(expr) -%}
case when {{ expr }} ~ '^[0-9]{2}/[0-9]{2}/[0-9]{4}$' then cast(strptime({{ expr }}, '%d/%m/%Y') as date) end
{%- endmacro %}

{% macro parse_iso_timestamp(expr) -%}
case when {{ expr }} ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}$' then cast({{ expr }} as timestamp) end
{%- endmacro %}

{% macro parse_iso_date(expr) -%}
case when {{ expr }} ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then cast({{ expr }} as date) end
{%- endmacro %}

{% macro hours_between(start_ts, end_ts) -%}
(extract(epoch from ({{ end_ts }} - {{ start_ts }})) / 3600.0)
{%- endmacro %}

{#- Production date: the night shift (22:00 to 06:00) belongs to the date on which it starts. -#}
{% macro production_date(ts) -%}
cast({{ ts }} - interval '6 hour' as date)
{%- endmacro %}

{% macro shift_of(ts) -%}
case when extract(hour from {{ ts }}) >= 6 and extract(hour from {{ ts }}) < 14 then 'T1'
     when extract(hour from {{ ts }}) >= 14 and extract(hour from {{ ts }}) < 22 then 'T2'
     else 'T3' end
{%- endmacro %}

{% macro month_start(expr) -%}
cast(date_trunc('month', {{ expr }}) as date)
{%- endmacro %}
