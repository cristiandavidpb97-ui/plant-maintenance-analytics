{#- Upper case, no accents, no punctuation, single spaces. Used to compare free text with the mapping tables.
    translate() comes before upper() because upper() does not touch accented letters in every database. -#}
{% macro normalize_text(expr) -%}
trim(regexp_replace(
    upper(translate(
        replace(replace(replace(coalesce({{ expr }}, ''), '.', ' '), ',', ' '), ':', ' '),
        'áéíóúÁÉÍÓÚñÑüÜ', 'aeiouAEIOUnNuU')),
    ' +', ' ', 'g'))
{%- endmacro %}

{#- 'ph07', 'PH 07', 'PH-7', ' PH-07 ' -> 'PH-07'. Anything that is not two letters plus one or two digits gives NULL. -#}
{% macro normalize_asset_code(expr) -%}
case
    when regexp_replace(upper(coalesce({{ expr }}, '')), '[^A-Z0-9]', '', 'g') ~ '^[A-Z]{2}[0-9]{1,2}$'
    then substr(regexp_replace(upper({{ expr }}), '[^A-Z0-9]', '', 'g'), 1, 2) || '-'
         || lpad(substr(regexp_replace(upper({{ expr }}), '[^A-Z0-9]', '', 'g'), 3), 2, '0')
end
{%- endmacro %}

{#- 'ot-2025-000123', 'OT 2025 000123', 'OT-2025-123' -> 'OT-2025-000123' -#}
{% macro normalize_order_number(expr) -%}
case
    when replace(upper(trim({{ expr }})), ' ', '-') ~ '^OT-[0-9]{4}-[0-9]{1,6}$'
    then 'OT-' || split_part(replace(upper(trim({{ expr }})), ' ', '-'), '-', 2) || '-'
         || lpad(split_part(replace(upper(trim({{ expr }})), ' ', '-'), '-', 3), 6, '0')
end
{%- endmacro %}

{#- '$ 1.234.567' or '1234567' -> 1234567.00 (Colombian pesos have no cents in these files) -#}
{% macro parse_money(expr) -%}
cast(nullif(regexp_replace(coalesce({{ expr }}, ''), '[^0-9]', '', 'g'), '') as numeric(18, 2))
{%- endmacro %}
