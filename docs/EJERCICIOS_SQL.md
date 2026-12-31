# Ejercicios de SQL sobre el modelo

Doce ejercicios para practicar con tus propios datos, de fácil a difícil. Trabaja sobre el esquema `marts`
(en DBeaver, conectado a `data/warehouse/pma.duckdb`). Intenta cada uno antes de abrir la solución.

Todas las soluciones corren igual en DuckDB y en PostgreSQL, y una prueba automática las ejecuta
(`tests/test_deliverables.py`), así que si cambias el modelo y una deja de funcionar, te enteras.

Reglas que te ahorran errores:

- Un indicador de razón se calcula dividiendo sumas: `sum(horas) / sum(fallas)`, nunca `avg(mtbf)`.
- Para dividir enteros escribe `1.0 *` o `100.0 *` adelante: en PostgreSQL `5 / 2` da `2`.
- `round()` con decimales necesita `numeric`: `round(cast(x as numeric(18, 4)), 2)`.
- Una falla es `is_failure = true`. No todo correctivo es una falla.

## Nivel base

### 1. Órdenes y horas hombre por tipo de orden

Muestra, por tipo de orden (en español), cuántas órdenes hay y cuántas horas hombre suman. Sin las canceladas.

<details><summary>Solución</summary>

```sql
select
    t.order_type_name_es as tipo_de_orden,
    count(*) as ordenes,
    round(cast(sum(w.labour_hours) as numeric(18, 4)), 0) as horas_hombre
from marts.fct_work_orders as w
inner join marts.dim_order_type as t on t.order_type = w.order_type
where w.status <> 'CANCELADA'
group by t.order_type_name_es, t.sort_order
order by t.sort_order;
```

Qué mirar: se agrupa también por `sort_order` para poder ordenar por él.
</details>

### 2. Las cinco máquinas con más fallas en 2025

<details><summary>Solución</summary>

```sql
select
    a.asset_id,
    a.asset_name,
    count(*) as fallas
from marts.fct_work_orders as w
inner join marts.dim_asset as a on a.asset_id = w.asset_id
inner join marts.dim_date as d on d.date_day = w.date_day
where w.is_failure
  and d.year_number = 2025
  and w.asset_id <> 'DESCONOCIDO'
group by a.asset_id, a.asset_name
order by count(*) desc, a.asset_id
limit 5;
```

Qué mirar: el año sale de la dimensión de fechas, no de una función sobre la fecha. Así se filtra en Power BI.
</details>

### 3. Qué porcentaje de las fallas ocurre en cada turno

<details><summary>Solución</summary>

```sql
select
    s.shift_name_es as turno,
    count(*) as fallas,
    round(cast(100.0 * count(*) / sum(count(*)) over () as numeric(18, 4)), 1) as porcentaje
from marts.fct_work_orders as w
inner join marts.dim_shift as s on s.shift_id = w.shift_id
where w.is_failure
group by s.shift_name_es, s.sort_order
order by s.sort_order;
```

Qué mirar: `sum(count(*)) over ()` es una ventana sobre el resultado ya agrupado: el total de todas las filas.
</details>

## Nivel medio

### 4. Disponibilidad por área y por año

<details><summary>Solución</summary>

```sql
select
    a.area_name_es as area,
    d.year_number as anio,
    round(cast(100.0 * sum(f.operating_hours) / sum(f.scheduled_hours) as numeric(18, 4)), 2) as disponibilidad_pct
from marts.fct_asset_shift as f
inner join marts.dim_asset as a on a.asset_id = f.asset_id
inner join marts.dim_date as d on d.date_day = f.date_day
group by a.area_name_es, d.year_number
order by a.area_name_es, d.year_number;
```

Qué mirar: razón de sumas. Si promediaras la disponibilidad de cada turno, una máquina con pocos turnos pesaría igual
que una con muchos.
</details>

### 5. Media y mediana del tiempo de reparación por sistema

<details><summary>Solución</summary>

```sql
select
    c.system_name_es as sistema,
    count(*) as fallas,
    round(cast(avg(w.repair_hours) as numeric(18, 4)), 2) as media_horas,
    round(cast(percentile_cont(0.5) within group (order by w.repair_hours) as numeric(18, 4)), 2) as mediana_horas
from marts.fct_work_orders as w
inner join marts.dim_component as c on c.component_id = w.component_id
where w.is_failure
  and w.status = 'CERRADA'
  and c.system_id not in ('ND', 'NA')
group by c.system_name_es
order by avg(w.repair_hours) desc;
```

Qué mirar: la media es entre dos y cuatro veces la mediana. Unas pocas reparaciones de varios días la suben.
</details>

### 6. Pareto del gasto en repuestos por familia

Gasto por familia de repuesto (`part_family`) con su porcentaje y su porcentaje acumulado.

<details><summary>Solución</summary>

```sql
with por_familia as (
    select
        p.part_family as familia,
        sum(u.line_cost) as costo
    from marts.fct_parts_usage as u
    inner join marts.dim_part as p on p.part_code = u.part_code
    group by p.part_family
)

select
    familia,
    round(cast(costo / 1000000.0 as numeric(18, 4)), 1) as costo_mcop,
    round(cast(100.0 * costo / sum(costo) over () as numeric(18, 4)), 1) as porcentaje,
    round(cast(100.0 * sum(costo) over (order by costo desc rows between unbounded preceding and current row)
        / sum(costo) over () as numeric(18, 4)), 1) as acumulado_pct
from por_familia
order by costo desc;
```

Qué mirar: dos ventanas distintas. `over ()` es el total; `over (order by ... rows between ...)` es el acumulado.
</details>

## Nivel alto

### 7. Días entre fallas consecutivas de cada máquina

Para cada máquina: número de fallas, mediana de días entre una falla y la siguiente, y la racha más corta.

<details><summary>Solución</summary>

```sql
with fallas as (
    select
        asset_id,
        reported_at,
        lag(reported_at) over (partition by asset_id order by reported_at) as falla_anterior
    from marts.fct_work_orders
    where is_failure
      and asset_id <> 'DESCONOCIDO'
),

intervalos as (
    select
        asset_id,
        extract(epoch from (reported_at - falla_anterior)) / 86400.0 as dias
    from fallas
    where falla_anterior is not null
)

select
    asset_id,
    count(*) + 1 as fallas,
    round(cast(percentile_cont(0.5) within group (order by dias) as numeric(18, 4)), 1) as mediana_dias,
    round(cast(min(dias) as numeric(18, 4)), 2) as minimo_dias
from intervalos
group by asset_id
order by percentile_cont(0.5) within group (order by dias)
limit 10;
```

Qué mirar: `lag()` trae el valor de la fila anterior dentro de la partición. La primera falla de cada máquina no tiene
anterior y se descarta.
</details>

### 8. Promedio móvil de tres meses de las fallas de Estampado

<details><summary>Solución</summary>

```sql
with mensual as (
    select
        k.month_start,
        sum(k.failures) as fallas
    from marts.kpi_asset_month as k
    inner join marts.dim_asset as a on a.asset_id = k.asset_id
    where a.area_name_es = 'Estampado'
    group by k.month_start
)

select
    month_start,
    fallas,
    round(cast(avg(fallas) over (order by month_start rows between 2 preceding and current row) as numeric(18, 4)), 1) as promedio_3_meses
from mensual
order by month_start;
```

Qué mirar: `rows between 2 preceding and current row` son tres filas: el mes y los dos anteriores.
</details>

### 9. Ranking de técnicos dentro de su especialidad

Para cada técnico: fallas atendidas, mediana de reparación y su puesto dentro de su especialidad (1 = más fallas).

<details><summary>Solución</summary>

```sql
with por_tecnico as (
    select
        t.technician_name,
        t.specialty,
        count(*) as fallas,
        percentile_cont(0.5) within group (order by w.repair_hours) as mediana_reparacion
    from marts.fct_work_orders as w
    inner join marts.dim_technician as t on t.technician_id = w.technician_id
    where w.is_failure
      and w.status = 'CERRADA'
      and t.specialty <> 'ND'
    group by t.technician_name, t.specialty
)

select
    specialty as especialidad,
    technician_name as tecnico,
    fallas,
    round(cast(mediana_reparacion as numeric(18, 4)), 2) as mediana_horas,
    dense_rank() over (partition by specialty order by fallas desc) as puesto
from por_tecnico
order by specialty, puesto, technician_name;
```

Qué mirar: `dense_rank()` no deja huecos cuando hay empates; `rank()` sí. Ojo al interpretar: quien atiende más fallas
no es mejor ni peor, depende del turno y de las máquinas que le tocan.
</details>

## Nivel experto

### 10. Máquinas cuyo MTBF empeoró más de 20 % de 2025 a 2026

<details><summary>Solución</summary>

```sql
with anual as (
    select
        k.asset_id,
        d.year_number,
        sum(k.operating_hours) as horas,
        sum(k.failures) as fallas
    from marts.kpi_asset_month as k
    inner join (select distinct month_start, year_number from marts.dim_date) as d on d.month_start = k.month_start
    where k.asset_id <> 'DESCONOCIDO'
    group by k.asset_id, d.year_number
),

comparado as (
    select
        a.asset_id,
        a.horas / nullif(a.fallas, 0) as mtbf_2025,
        b.horas / nullif(b.fallas, 0) as mtbf_2026
    from anual as a
    inner join anual as b on b.asset_id = a.asset_id and b.year_number = 2026
    where a.year_number = 2025
      and a.fallas >= 10
      and b.fallas >= 10
)

select
    asset_id,
    round(cast(mtbf_2025 as numeric(18, 4)), 0) as mtbf_2025,
    round(cast(mtbf_2026 as numeric(18, 4)), 0) as mtbf_2026,
    round(cast(100.0 * (mtbf_2026 / mtbf_2025 - 1) as numeric(18, 4)), 1) as cambio_pct
from comparado
where mtbf_2026 < 0.8 * mtbf_2025
order by mtbf_2026 / mtbf_2025;
```

Qué mirar: la tabla se une consigo misma (*self join*) para poner dos años en la misma fila. El filtro de 10 fallas
evita sacar conclusiones con tres datos.
</details>

### 11. Fallas que ocurren en la semana siguiente a un preventivo

Para cada plan (mensual y trimestral): de las fallas del periodo, cuántas ocurrieron en la misma máquina dentro de los
7 días siguientes a un preventivo de ese plan.

<details><summary>Solución</summary>

```sql
with preventivos as (
    select asset_id, plan_code, executed_date
    from marts.fct_pm_compliance
    where plan_code in ('MENS', 'TRIM')
      and executed_date is not null
),

fallas as (
    select order_number, asset_id, cast(reported_at as date) as fecha
    from marts.fct_work_orders
    where is_failure
      and asset_id <> 'DESCONOCIDO'
),

despues_de_preventivo as (
    select distinct p.plan_code, f.order_number
    from fallas as f
    inner join preventivos as p
        on p.asset_id = f.asset_id
        and f.fecha > p.executed_date
        and f.fecha <= p.executed_date + 7
)

select
    d.plan_code as plan,
    count(*) as fallas_en_los_7_dias_siguientes,
    (select count(*) from fallas) as fallas_totales,
    round(cast(100.0 * count(*) / (select count(*) from fallas) as numeric(18, 4)), 1) as porcentaje
from despues_de_preventivo as d
group by d.plan_code
order by d.plan_code;
```

Qué mirar: el `join` es por rango de fechas, no por igualdad. Con el preventivo mensual cada 28 días, cerca de una
cuarta parte del tiempo cae dentro de esos 7 días: que el 25 % de las fallas esté ahí es lo esperado por azar, no una
señal de que el preventivo dañe las máquinas. Comparar siempre contra lo que saldría sin efecto.
</details>

### 12. Paro no programado por día de la semana y turno

Porcentaje del tiempo programado que se pierde por fallas, por día de la semana y turno.

<details><summary>Solución</summary>

```sql
select
    d.day_of_week,
    d.day_name_es as dia,
    s.shift_name_es as turno,
    round(cast(sum(f.scheduled_hours) as numeric(18, 4)), 0) as horas_programadas,
    round(cast(100.0 * sum(f.unplanned_down_hours) / sum(f.scheduled_hours) as numeric(18, 4)), 2) as paro_no_programado_pct
from marts.fct_asset_shift as f
inner join marts.dim_date as d on d.date_day = f.date_day
inner join marts.dim_shift as s on s.shift_id = f.shift_id
group by d.day_of_week, d.day_name_es, s.shift_name_es, s.sort_order
order by d.day_of_week, s.sort_order;
```

Qué mirar: la noche y el sábado pierden más que el resto. No fallan más máquinas en esos turnos: las fallas de
instrumentación esperan al instrumentista, que trabaja en la mañana de lunes a viernes (consulta 18).
</details>
