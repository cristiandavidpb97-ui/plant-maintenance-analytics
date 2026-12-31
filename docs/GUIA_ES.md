# Guía en español: qué hace cada pieza y por qué

Esta guía es para que estudies el repositorio **en orden** y puedas explicar cada pieza como tuya. Léela con el
código abierto al lado. Tiempo de estudio: unas 15 horas repartidas en dos semanas (el plan está al final).

La idea central cabe en una frase: **los archivos de un sistema de mantenimiento llegan sucios, se limpian con reglas
escritas en SQL y probadas, y terminan en un modelo estrella del que salen los indicadores.**

## 0. Mapa mental (10 minutos)

```
config/plant.yaml ──► simulador ──► data/raw/    (lo que "exporta" el CMMS, el almacén y producción: sucio)
                               └──► data/truth/  (lo que de verdad pasó: la hoja de respuestas)

data/raw/ ──► load.py ──► esquema raw       (todo como texto, sin tocar)
                              │
                              ▼  dbt (carpeta transform/)
                          staging           11 vistas: tipos de dato, códigos, un formato común
                              │
                              ▼
                          intermediate      9 tablas: las 21 reglas de limpieza
                              │
                              ▼
                          marts             9 dimensiones + 5 hechos + 4 tablas de indicadores + 2 de calidad
                              │
        ┌──────────────┬──────┴───────┬──────────────────┐
        ▼              ▼              ▼                  ▼
  sql/analysis   exports/powerbi   validate.py      findings.py
  18 consultas   CSV del modelo    contra la verdad  hallazgos e informe
                   │
          ┌────────┴────────┐
          ▼                 ▼
  Power BI (proyecto)  app/ (Streamlit)
```

Tres palabras que vas a usar todo el tiempo:

- **CMMS**: el sistema donde mantenimiento registra las órdenes de trabajo (en tu planta tendrá otro nombre).
- **ELT**: *extract, load, transform*. Primero se carga todo como viene y después se transforma dentro de la base de
  datos. Lo contrario es ETL, donde se limpia antes de cargar. Aquí es ELT: Python solo carga, SQL limpia.
- **dbt**: la herramienta que organiza el SQL en modelos que dependen unos de otros, los corre en orden y los prueba.

## 1. Correrlo (30 minutos)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python scripts\run_pipeline.py
```

Cada paso imprime su nombre entre corchetes. Lo que tienes que ver:

| Paso | Qué hace | Señal de que salió bien |
|---|---|---|
| `[load]` | Copia los 10 archivos de `data/raw` al esquema `raw` | `93,662 rows into schema raw` |
| `[build]` | `dbt build`: semillas, modelos y pruebas | `PASS=242 WARN=0 ERROR=0` |
| `[export]` | Escribe el modelo estrella en `exports/powerbi` | `20 tables` |
| `[queries]` | Corre las 18 consultas de `sql/analysis` | `18 queries` |
| `[validate]` | Compara con la verdad | `largest error ... 1.51 %` |
| `[powerbi]` | Regenera M, relaciones y valores esperados; avisa si el proyecto de Power BI quedó viejo | `3 files` |
| `[figures]` | Dibuja gráficas y maquetas | `14 images` |
| `[report]` | Hallazgos e informe PDF | ruta del PDF |
| `[docs]` | Diccionario de datos | `docs/DICCIONARIO.md` |

Después: `pytest -q` (86 pruebas) y `streamlit run app\Home.py`.

Dos corridas seguidas dejan exactamente los mismos archivos. La primera vez que lo corras en tu computador,
`git status` puede mostrar como modificados las imágenes y el PDF: se ven igual, pero otra versión de las librerías
los escribe con otros bytes. Los datos, las tablas y los documentos no cambian. Las gráficas usan una fuente que viene
en el repositorio (`assets/fonts`): no tienes que instalar nada.

Para mirar la base de datos con tus propias consultas, lo más cómodo es **DBeaver** (gratis): conexión nueva de tipo
DuckDB apuntando a `data\warehouse\pma.duckdb`. Vas a ver los esquemas `raw`, `staging`, `intermediate`, `marts` y `ref`.

## 2. Los datos crudos (1 hora)

Abre los archivos de `data/raw` antes de leer código. La mitad del oficio de analista es mirar los datos.

| Archivo | De dónde vendría | Trampas |
|---|---|---|
| `ordenes_trabajo_2024.csv` | CMMS viejo | Separador `;`, codificación Latin-1, fechas `dd/mm/aaaa`, coma decimal, `$ 104.995`, y una fila final `Total registros: 6251` |
| `ordenes_trabajo_2025.csv` | CMMS nuevo | Separador `,`, UTF-8, fechas ISO, tipos en código (`CM-E`, `PM`), otros nombres de columna |
| `ordenes_trabajo_2026.csv` | CMMS nuevo | Igual a 2025 más la columna `turno`; el paro de máquina pasa de `1/0` a `true/false` |
| `consumo_repuestos.csv` | Almacén (ERP) | Salidas sin orden, órdenes mal escritas, líneas repetidas, devoluciones en negativo |
| `paros_produccion.csv` | Bitácora de producción | Horas redondeadas a 5 minutos, paros repetidos, causas mal elegidas, paros que nadie anotó |
| `equipos.xlsx` | Hoja de Excel de mantenimiento | Máquinas repetidas en minúscula, criticidad vacía |
| `tecnicos.csv`, `repuestos.csv`, `calendario_turnos.csv`, `festivos.csv` | Maestros | Limpios |

Ejercicio: abre `ordenes_trabajo_2025.csv` y busca a mano una orden duplicada, un equipo escrito raro (`ph07`,
`PRENSA HIDRAULICA 07`) y unas horas hombre en formato extraño (`2h30`, `150 min`). Si los encuentras tú, entiendes
para qué existe cada regla.

**De dónde salen.** No son de ninguna empresa: los genera `src/pma/simulate/`. El simulador crea primero la historia
verdadera de la planta y después la *ensucia* con tasas de error que están en `config/plant.yaml` (sección `dirty`).
El detalle está en [SIMULADOR.md](SIMULADOR.md). No necesitas entender el simulador para defender el proyecto, pero sí
saber explicar por qué usaste datos simulados: porque los datos de tu empresa son de tu empresa, y porque con un
simulador existe una verdad contra la cual medir.

## 3. La carga: `src/pma/load.py` (30 minutos)

Hace tres cosas y nada más:

1. Lee cada archivo con pandas **como texto** (`dtype=str`). No convierte fechas ni números.
2. Normaliza los nombres de columna con `snake()`: `N° Orden` pasa a `n_orden`, `Paró máquina` a `paro_maquina`.
3. Agrega `_archivo` y `_fila` (el número de línea en el archivo) y escribe la tabla en el esquema `raw`.

Por qué todo como texto: si pandas convierte `2,50` o `09/01/2024` por su cuenta, las decisiones de limpieza quedan
escondidas en Python y nadie las puede auditar. En texto, cada conversión es una línea de SQL que se puede leer.

Por qué `_archivo` y `_fila`: para poder volver de cualquier fila del modelo al renglón exacto del archivo original.
Eso se llama **trazabilidad** y es lo primero que pide un auditor.

## 4. dbt en 30 minutos

Abre `transform/`. Lo que hay:

| Carpeta o archivo | Qué es |
|---|---|
| `dbt_project.yml` | Nombre del proyecto, variables y cómo se materializa cada carpeta (vista o tabla) |
| `profiles.yml` | A qué base se conecta: DuckDB por defecto, PostgreSQL con `--target postgres` |
| `models/` | Un archivo `.sql` por modelo. Cada uno es un `select`; dbt crea la vista o la tabla |
| `seeds/` | CSV pequeños que dbt carga como tablas: catálogos (`ref_*`) y tablas de equivalencias (`map_*`) |
| `macros/` | Funciones reutilizables en Jinja: `normalize_text`, `parse_dmy_timestamp`, `hours_between`... |
| `tests/` | Pruebas escritas como consultas: pasan si no devuelven filas |
| `models/**/_*.yml` | Descripciones y pruebas declaradas de cada modelo y columna |

Las dos funciones que hacen que dbt sea dbt:

- `{{ source('cmms', 'ordenes_2024') }}` apunta a una tabla cruda.
- `{{ ref('stg_cmms__work_orders') }}` apunta a otro modelo. Con los `ref`, dbt arma el grafo de dependencias y sabe
  en qué orden construir.

Comandos (desde `transform/`):

```powershell
dbt build --profiles-dir .                                # todo: semillas, modelos y pruebas
dbt build --profiles-dir . --select int_work_orders__cleaned+   # ese modelo y todo lo que depende de él
dbt test  --profiles-dir . --select fct_work_orders       # solo las pruebas de un modelo
dbt docs generate --profiles-dir . ; dbt docs serve --profiles-dir .   # documentación con el grafo
```

Convención de nombres: `stg_<sistema>__<entidad>` para staging, `int_<entidad>__<verbo>` para intermediate,
`dim_`, `fct_`, `kpi_` y `dq_` para marts. Con solo leer el nombre sabes en qué capa estás.

## 5. Staging: leer cada archivo (1 hora)

Regla de la capa: **solo leer, no reparar.** Aquí se asignan tipos, se decodifican etiquetas y se llevan los tres
formatos de órdenes a las mismas columnas.

- `base_cmms__ordenes_2024.sql`, `_2025`, `_2026`: un modelo por formato. Mira cómo el de 2024 usa
  `parse_dmy_timestamp` y los otros `parse_iso_timestamp`. La regla R01 está aquí: `where n_orden ~ '^OT-[0-9]{4}-[0-9]{6}$'`
  deja pasar solo números de orden reales y con eso se va el pie de página.
- `stg_cmms__work_orders.sql`: `union all` de los tres y traducción de etiquetas con `left join` a las semillas
  `map_*`. Aquí están las reglas R13 (horas hombre) y la conversión de plata.

Mira este pedazo, que resuelve cuatro formatos de horas con expresiones regulares:

```sql
case
    when u.labour_hours_raw ~ '^[0-9]+([.,][0-9]+)?$' then cast(replace(u.labour_hours_raw, ',', '.') as double precision)
    when u.labour_hours_raw ~ '^[0-9]+h[0-9]{2}$'     then ... horas + minutos / 60
    when u.labour_hours_raw ~ '^[0-9]+ min$'          then ... minutos / 60
    when u.labour_hours_raw ~ '^[0-9]+:[0-9]{2}$'     then ... horas + minutos / 60
end as labour_hours
```

Dos cosas para explicar en entrevista: cada patrón empieza con `^` y termina con `$` (tiene que coincidir el texto
completo), y lo que no coincide con ninguno queda en `NULL` en lugar de tumbar la corrida.

La macro `parse_dmy_timestamp` es el único punto donde DuckDB y PostgreSQL necesitan código distinto (`strptime`
contra `to_timestamp`). Se resuelve con `adapter.dispatch`: dbt elige la versión según la base de datos.

## 6. Intermediate: las reglas (3 horas)

Es la parte más importante del proyecto. Estúdiala modelo por modelo, en este orden.

**`int_work_orders__deduplicated` (R02).** Una orden puede venir dos veces: copia exacta o una foto vieja en la que
todavía estaba abierta. Se numera cada copia con `row_number()` y se deja la mejor:

```sql
row_number() over (
    partition by w.order_number
    order by case when w.status = 'CERRADA' then 0 else 1 end,          -- primero la cerrada
             case when w.finished_at_raw is not null then 0 else 1 end, -- después la que tiene fecha de fin
             w.source_file desc, w.source_row desc
) as copy_rank
```

No se usa `select distinct` porque las dos copias no son idénticas: hay que **decidir** cuál es la buena.

**`int_work_orders__standardized` (R03 a R07, R11, R12).**
- Equipo: `normalize_asset_code` lleva `ph07`, `PH 7` y ` PH-07 ` a `PH-07`. Si está escrito por nombre, se busca en
  la semilla `map_asset_alias`. Si no aparece, queda `DESCONOCIDO` y se anota en `asset_match`.
- Fechas invertidas (R06): si el fin es anterior al inicio, se intercambian.
- Año equivocado (R07): si el trabajo parece durar más de 300 días y al restar un año sigue teniendo sentido, se resta.
- Emergencia registrada como preventivo (R11): un preventivo de verdad tiene plan y no tiene fecha de reporte.
  Uno que no tiene plan y sí tiene fecha de reporte es un correctivo mal clasificado.

**`int_work_orders__classified` (R09 y R10).** Cuando el técnico no llenó el componente, se busca en la descripción.
El `join` no es por igualdad sino por contenido: `strpos(o.description_norm, k.keyword) > 0`. Si coinciden varias
palabras clave gana la más larga (`bomba de lubricación` le gana a `bomba`).

**`int_stops__cleaned` y `int_stops__matched`.** Los paros de producción se emparejan con la orden que los explica:
misma máquina y hora de inicio a menos de 30 minutos. Dos `row_number()` garantizan que cada paro tenga a lo sumo una
orden y cada orden a lo sumo un paro.

**`int_work_orders__cleaned` (R08).** A las órdenes cerradas sin fecha de fin se les calcula una. Primera opción: el
fin del paro que anotó producción, menos el retraso típico entre el fin de la reparación y el arranque (la mediana de
los casos en que se conocen las dos horas). Segunda opción: inicio + horas hombre / técnicos. La columna
`finish_source` dice cuál se usó. Esta es la regla para lucirte: **una segunda fuente repara a la primera.**

**`int_parts_issues__cleaned` (R14 a R17).** Copias fuera, devoluciones neteadas con `sum(quantity)`, y las salidas
sin orden válida se conservan aparte: es plata real aunque no sea de ninguna máquina.

**`int_downtime__intervals` e `int_downtime__by_shift`.** Cada paro es un intervalo (desde, hasta). Para saber cuánta
producción se perdió hay que cruzarlo con los turnos programados. Ese cruce es un **join por traslape de intervalos**:

```sql
on s.area_id = a.area_id
and s.shift_start < i.down_to      -- el turno empieza antes de que termine el paro
and s.shift_end   > i.down_from    -- y termina después de que empieza
```

Una máquina que se repara un domingo sin producción no pierde horas programadas. Por eso el paro *por reloj* (178.795
horas sin limpiar) no es el paro *de producción* (22.002 horas).

## 7. Marts: el modelo estrella (2 horas)

**Hecho** = algo que pasó y se mide (una orden, un turno, una salida de almacén). **Dimensión** = por dónde se mira
(máquina, fecha, turno, componente). Una tabla de hechos tiene llaves a las dimensiones y números para sumar.

Lo primero que se define de un hecho es su **grano**: qué representa una fila.

| Tabla | Grano | Para qué |
|---|---|---|
| `fct_work_orders` | una orden | Fallas, tiempos de reparación, costos |
| `fct_asset_shift` | una máquina en un turno programado | Horas programadas, de paro y de operación |
| `fct_parts_usage` | una orden y un repuesto | Consumo de repuestos |
| `fct_production_stops` | un paro anotado por producción | Tiempo perdido por causa, conciliación |
| `fct_pm_compliance` | un preventivo que debía hacerse | Cumplimiento del plan |

Tres decisiones del modelo que te van a preguntar:

1. **Miembros desconocidos.** `dim_asset` tiene la fila `DESCONOCIDO` y `dim_component` tiene `SIN_CLASIFICAR` y
   `NO_APLICA`. Así ninguna orden queda con una llave vacía, las pruebas de relación pasan y la plata de esas órdenes
   no desaparece del total.
2. **Razón de sumas.** El MTBF de la planta es la suma de las horas de operación entre la suma de las fallas. No es
   el promedio de los MTBF de las máquinas ni de los meses. `kpi_asset_month` guarda los componentes (horas, fallas)
   para que cualquier agregación se pueda recalcular bien.
3. **Dos hechos, un indicador.** Las horas están en `fct_asset_shift` y las fallas en `fct_work_orders`. Se pueden
   dividir porque las dos tablas comparten `dim_date` y `dim_asset` (*dimensiones conformadas*).

Definiciones (apréndelas de memoria):

- **Falla** = correctivo de emergencia que paró la máquina.
- **MTBF** = horas de operación / fallas. **MTTR** = duración media de la reparación de una falla.
- **Disponibilidad** = horas de operación / horas programadas.
- **Horas de operación** = horas programadas − paro no programado − paro programado.
- **Cumplimiento del preventivo** = trabajos hechos dentro de la tolerancia de su plan / trabajos que ya debían estar hechos.

## 8. Las 18 consultas (3 horas)

Están en `sql/analysis/`, numeradas. Cada una empieza con la pregunta, la técnica y cómo leer el resultado. Los
resultados están en [SQL_RESULTS.md](SQL_RESULTS.md). Orden sugerido, de fácil a difícil:

| Nivel | Consultas | Qué practicas |
|---|---|---|
| Base | 13, 14, 15, 17 | `group by`, agregación condicional con `case`, porcentaje del total |
| Medio | 01, 02, 04, 10, 12 | Ventanas (`sum() over`, ventana móvil), percentiles, rangos de antigüedad |
| Alto | 05, 06, 08, 09, 16 | `lag()`, series mensuales cruzadas, métricas derivadas |
| Experto | 03, 07, 11, 18 | Tasa por exposición, grupo de control, conciliación de dos fuentes |

Cómo estudiar una consulta: (1) lee la pregunta y trata de escribirla tú, (2) córrela en DBeaver CTE por CTE,
(3) cambia algo (otra área, otra máquina) y predice el resultado antes de correr.

## 9. La validación: `src/pma/validate.py` (1 hora)

Compara el modelo limpio con `data/truth` en cuatro niveles: planta, clase de máquina, máquina por mes y orden por
orden. El resultado es [CALIDAD_DE_DATOS.md](CALIDAD_DE_DATOS.md). Lo que tienes que poder decir:

- Las fallas se cuentan exactas (4.193) y el MTBF queda a 0,03 % de la verdad.
- El paro no programado queda 1,5 % por debajo, y se sabe por qué: el CMMS registra la hora del reporte, que llega
  minutos después de la falla, y hay 73 órdenes sin equipo identificable.
- Sin limpiar, el MTTR se multiplica por 8.
- En una planta real no hay verdad. Quedan las pruebas de dbt, la conciliación con producción y sentarse con la gente
  de mantenimiento a revisar los casos raros.

## 10. Simulador de costos: `src/pma/costsim.py` (1 hora)

Es aritmética: una línea base (fallas, horas de paro y costos por año) y un escenario (porcentaje de fallas que se
evitan, porcentaje en que se acortan los paros, inversión, costo anual). Devuelve ahorro neto, valor presente neto y
tiempo de recuperación. Lee `evaluate()` completa: son 20 líneas. Las pruebas de `tests/test_costsim.py` verifican
cada regla con números que puedes hacer a mano.

## 11. App y Power BI (4 horas)

- La app (`app/`) lee solo los CSV de `exports/powerbi`. No necesita base de datos, por eso se puede publicar gratis.
- El informe de Power BI está en `powerbi/mantenimiento_planta.pbip`: ábrelo, actualízalo y compara las tarjetas con
  los valores esperados ([la guía](../powerbi/GUIA_POWERBI.md), camino A). Después ármalo una vez a mano con el kit
  (camino B): es la única forma de poder explicarlo en una entrevista. Hazlo con calma.

## 12. Pruebas y CI (1 hora)

Hay dos familias de pruebas:

- **De datos (dbt, 184).** Llaves únicas y no nulas, relaciones entre hechos y dimensiones, valores permitidos, horas
  que suman, plata que no se pierde al quitar duplicados. Corren con `dbt build`.
- **De código y de resultados (pytest, 86).** El simulador es reproducible, el modelo limpio queda cerca de la verdad,
  las consultas recuperan los patrones sembrados, el simulador de costos calcula bien, el kit de Power BI coincide con
  los datos y el proyecto de Power BI pasa los esquemas de Microsoft y sus propias revisiones.

`.github/workflows/ci.yml` corre todo en cada `push`, y un segundo trabajo levanta PostgreSQL y comprueba que las 18
consultas dan lo mismo que en DuckDB.

## 13. Plan de estudio (dos semanas, 1 a 1,5 horas por día)

| Día | Qué hacer | Cómo saber que lo lograste |
|---|---|---|
| 1 | Secciones 0 y 1: correr todo y abrir la app | Ves `PASS=242` y la app abre |
| 2 | Sección 2: abrir los archivos crudos | Encontraste a mano tres errores distintos |
| 3 | Secciones 3 y 4: carga y dbt | Explicas `source`, `ref` y qué es una semilla |
| 4 | Sección 5: staging | Explicas por qué todo entra como texto |
| 5 | Sección 6: duplicados y equipos | Reescribes el `row_number()` sin mirar |
| 6 | Sección 6: fechas, clasificación, imputación | Explicas R06, R07, R08 y R11 con un ejemplo |
| 7 | Sección 6: intervalos y turnos | Dibujas en papel el traslape de un paro con dos turnos |
| 8 | Sección 7: modelo estrella | Dices el grano de las cinco tablas de hechos |
| 9 | Sección 8: consultas base y medias | Resolviste los ejercicios 1 a 6 |
| 10 | Sección 8: consultas altas y expertas | Resolviste los ejercicios 7 a 12 |
| 11 | Secciones 9 y 10 | Explicas la tabla "sin limpiar, limpio, verdad" |
| 12 y 13 | Power BI: abrir el proyecto (camino A) y armarlo a mano (camino B) | Tus tarjetas dan los valores esperados en los dos |
| 14 | [ENTREVISTA.md](ENTREVISTA.md) en voz alta | Respondes 10 preguntas sin leer |

Los ejercicios están en [EJERCICIOS_SQL.md](EJERCICIOS_SQL.md).

## 14. Antes de publicarlo

1. Completa la lista de [WHAT_I_BUILT.md](../WHAT_I_BUILT.md) y ajústala a lo que de verdad hiciste.
2. Cambia `<your-user>` en el README por tu usuario de GitHub.
3. Sigue [DEPLOY.md](DEPLOY.md).
4. Nunca agregues datos, nombres, fotos ni capturas de tu empresa. Tu oficio sí; tu empresa no.
