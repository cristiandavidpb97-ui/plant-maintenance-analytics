# Arquitectura y decisiones

## Capas

| Capa | Esquema | Qué contiene | Materialización | Regla |
|---|---|---|---|---|
| Crudo | `raw` | Los 10 archivos tal como llegan, todo como texto, con archivo y número de fila | Tablas cargadas por `load.py` | No se toca |
| Staging | `staging` | 11 modelos: tipos de dato, etiquetas decodificadas, un formato común para las órdenes | Vistas | Solo leer, no reparar |
| Intermediate | `intermediate` | 9 modelos: las reglas de limpieza y el reparto del paro por turnos | Tablas | Cada reparación deja una marca |
| Marts | `marts` | 9 dimensiones, 5 hechos, 4 tablas de indicadores, 2 de calidad | Tablas | Lo único que consume un informe |
| Referencia | `ref` | 18 semillas: catálogos y tablas de equivalencias | Tablas (dbt seed) | Las mantiene el analista |

```mermaid
flowchart TD
    subgraph staging
        b24[base_cmms__ordenes_2024] --> swo[stg_cmms__work_orders]
        b25[base_cmms__ordenes_2025] --> swo
        b26[base_cmms__ordenes_2026] --> swo
        sa[stg_cmms__assets]
        sp[stg_erp__parts_issues]
        ss[stg_prod__stops]
        sc[stg_prod__shift_calendar]
    end
    subgraph intermediate
        swo --> d[int_work_orders__deduplicated] --> st[int_work_orders__standardized] --> cl[int_work_orders__classified]
        ss --> sk[int_stops__cleaned] --> sm[int_stops__matched]
        cl --> sm
        cl --> wc[int_work_orders__cleaned]
        sm --> wc
        sp --> pc[int_parts_issues__cleaned]
        cl --> pc
        wc --> di[int_downtime__intervals] --> ds[int_downtime__by_shift]
        sc --> ds
    end
    subgraph marts
        wc --> fwo[fct_work_orders]
        pc --> fwo
        ds --> fwo
        ds --> fas[fct_asset_shift]
        sc --> fas
        pc --> fpu[fct_parts_usage]
        sk --> fps[fct_production_stops]
        wc --> fpm[fct_pm_compliance]
        fwo --> k1[kpi_asset_month]
        fas --> k1
        fwo --> k2[kpi_asset_component]
        fpm --> k3[kpi_pm_compliance_month]
        fwo --> k4[kpi_backlog_week]
    end
```

## Decisiones y por qué

**ELT y no ETL.** Python carga los archivos como texto y SQL hace toda la limpieza. Una conversión hecha por pandas
al leer queda escondida; en SQL cada regla es un modelo con nombre, con pruebas y con un conteo de filas afectadas.

**dbt.** Da tres cosas que un conjunto de scripts no da: el orden de ejecución sale de las dependencias (`ref`), las
pruebas viven al lado de los modelos y la documentación sale de los mismos archivos.

**DuckDB por defecto, PostgreSQL comprobado.** DuckDB es un archivo: cualquiera clona y corre sin instalar un
servidor. PostgreSQL es lo que hay en la mayoría de las empresas. Los modelos evitan sintaxis propia de un motor
(`QUALIFY`, `SELECT * EXCLUDE`, `strftime`) y el único punto distinto, convertir texto en fecha, es una macro con
`adapter.dispatch`. Una prueba corre las 18 consultas en los dos motores y exige el mismo resultado.

Reglas de SQL portable que se siguieron:

- Expresiones regulares siempre ancladas (`^...$`): así el operador `~` significa lo mismo en los dos motores.
- División con `1.0 *` o `100.0 *` adelante: entre enteros, PostgreSQL trunca y DuckDB no.
- `cast(x as numeric(18, 4))` antes de `round()`: sin precisión explícita, cada motor redondea distinto en el borde.
- Diferencia de fechas con `extract(epoch from (b - a)) / 3600.0`.
- Sin acentos antes de `upper()`: `translate()` primero, porque `upper('á')` depende de la configuración regional.

**Semillas para las equivalencias.** Las variantes de un nombre (`CM-E`, `Correctivo de emergencia`) y las palabras
clave de cada componente son datos, no código. En un CSV versionado las puede revisar alguien de mantenimiento.

**Llaves naturales.** Las dimensiones usan el código del negocio (`PH-07`, `HID_BOMBA`). En este tamaño son más
legibles que una llave sustituta y funcionan igual en Power BI. Con historia de cambios en las dimensiones
(una máquina que cambia de área) habría que pasar a llaves sustitutas y dimensiones de tipo 2.

**Miembros desconocidos.** `DESCONOCIDO`, `SIN_CLASIFICAR`, `NO_APLICA` y `SIN_ASIGNAR` existen como filas de las
dimensiones. Ninguna tabla de hechos tiene una llave vacía y ninguna orden desaparece de un total.

**Cada reparación deja marca.** `is_dates_swapped`, `is_finish_year_fixed`, `finish_source`, `component_source`,
`asset_match`. El informe puede mostrar qué parte de un indicador viene de datos corregidos.

**Razón de sumas.** Las tablas `kpi_*` guardan numeradores y denominadores, no solo la razón. Un MTBF de varios meses
o de varias máquinas se recalcula con las sumas.

**Un contrato para los informes.** `exports/powerbi/*.csv` es lo único que leen Power BI y la app. Si cambia una
columna, fallan las pruebas del kit antes de que falle el informe. El proyecto de Power BI
(`powerbi/mantenimiento_planta.pbip`) se escribe desde ese mismo contrato, y su prueba revisa que cada columna que usa
exista en los CSV y que sus valores conviertan al tipo declarado.

**Documentos generados.** `HALLAZGOS.md`, `CALIDAD_DE_DATOS.md`, `SQL_RESULTS.md` y `DICCIONARIO.md` los escribe el
pipeline con los números del momento. Los documentos escritos a mano que citan cifras (el README, la guía de Power BI)
tienen una prueba que avisa cuando una cifra queda vieja.

## Definiciones de los indicadores

| Indicador | Definición | De dónde sale |
|---|---|---|
| Falla | Correctivo de emergencia que paró la máquina | `fct_work_orders.is_failure` |
| Horas programadas | Turnos programados del área, desde que la máquina se instala hasta que se da de baja | `fct_asset_shift.scheduled_hours` |
| Paro no programado | Desde el reporte de la falla hasta el fin de la reparación, solo dentro de turnos programados | `fct_asset_shift.unplanned_down_hours` |
| Paro programado | Trabajo planeado que necesita la máquina parada, dentro de turnos programados | `fct_asset_shift.planned_down_hours` |
| Horas de operación | Programadas − paro no programado − paro programado | `fct_asset_shift.operating_hours` |
| Disponibilidad | Horas de operación / horas programadas | razón de sumas |
| MTBF | Horas de operación / fallas | razón de sumas entre dos hechos |
| MTTR | Promedio de (fin − inicio) de las fallas | `fct_work_orders.repair_hours` |
| Tiempo de respuesta | Inicio − reporte | `response_hours` |
| Espera | Tiempo de reparación − horas hombre / técnicos | `wait_hours` |
| Falla repetida | Mismo componente y misma máquina dentro de los 7 días siguientes a la reparación anterior | `is_repeat_failure` |
| Producción perdida | Paro no programado × costo por hora de paro de la máquina | `downtime_cost` |
| Cumplimiento del preventivo | Trabajos hechos dentro de la tolerancia / trabajos que ya debían estar hechos | `fct_pm_compliance.outcome` |

## Si esto fuera producción

Lo que cambiaría, y es buena respuesta a "¿qué le falta?":

- **Carga incremental.** Hoy se recarga todo. Con un CMMS vivo, las órdenes entran cada noche por fecha de
  modificación y los modelos grandes serían `incremental`.
- **Historia de las dimensiones.** `dbt snapshot` para saber qué criticidad tenía una máquina en cada fecha.
- **Orquestación.** Un programador (Airflow, Dagster o el propio dbt Cloud) con alertas cuando una prueba falla.
- **Frescura.** `dbt source freshness` para avisar si el CMMS dejó de exportar.
- **Diccionario vivo.** Un proceso para que mantenimiento revise cada mes las descripciones sin clasificar.
- **Permisos.** Los nombres de los técnicos son datos personales: el informe de desempeño no puede ser público.
