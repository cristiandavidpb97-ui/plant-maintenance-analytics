# Guía del informe de Power BI

El informe tiene tres páginas: confiabilidad, costos y preventivo con calidad de los datos. Hay dos caminos para tenerlo
en Power BI Desktop:

- **Camino A, 15 minutos: abrir el proyecto ya armado.** `mantenimiento_planta.pbip` es el informe completo guardado
  como proyecto de Power BI: el modelo, las 37 medidas y las tres páginas, en archivos de texto. Lo escribe
  `python scripts\pbip.py` a partir del mismo kit, y una prueba avisa si deja de coincidir con esta guía o con los datos.
- **Camino B, 3 a 4 horas: armarlo a mano con el kit.** Hazlo al menos una vez aunque abras el proyecto: en una
  entrevista te van a pedir que expliques el modelo y las medidas, y eso solo se aprende armándolo.

| Archivo | Qué es |
|---|---|
| `mantenimiento_planta.pbip` y sus dos carpetas | El informe como proyecto de Power BI (camino A) |
| `../exports/powerbi/*.csv` | Los datos: el modelo estrella que sale de dbt |
| `consultas_M.pq` | El código de Power Query de cada tabla, con sus tipos de dato |
| `relaciones.csv` | Las 20 relaciones del modelo |
| `medidas.dax` | Las 37 medidas, con una consulta de comprobación al final |
| `tema_pma.json` | Colores y tipografía del informe |
| `mockups/*.png` | Cómo debe quedar cada página, con los números reales |
| `valores_esperados.csv` | Lo que deben mostrar tus tarjetas: tu prueba |
| `recursos/` | Lo que el proyecto usa y no se escribe a mano: el tema base de Power BI y una copia de los esquemas JSON de Microsoft (licencia MIT) con los que se valida |

## Camino A. Abrir el proyecto ya armado (15 minutos)

1. Instala **Power BI Desktop** (gratis, Windows) o actualízalo a la versión actual. Si al abrir el proyecto muestra un
   aviso de características en versión preliminar, actívalas en **Archivo > Opciones y configuración > Opciones >
   Características en versión preliminar** (proyectos de Power BI `.pbip`, formato TMDL del modelo y formato PBIR del
   informe) y reinicia Power BI Desktop.
2. Pon el repositorio en `C:\datos\plant-maintenance-analytics`. Si lo tienes en otra carpeta, hay dos opciones: correr
   `python scripts\pbip.py` en esa copia, que escribe su ruta en el proyecto, o cambiarla dentro de Power BI en **Inicio >
   Transformar datos > Editar parámetros**: `CarpetaDatos` es la ruta completa de tu carpeta `exports\powerbi`, sin barra
   al final.
3. Doble clic en `powerbi\mantenimiento_planta.pbip`. Abre sin datos: el proyecto guarda el modelo, no los datos.
4. **Inicio > Actualizar.** Power BI lee los CSV de `exports\powerbi` en unos segundos. Después mira la vista de modelo:
   deben quedar las 20 relaciones de `relaciones.csv` y ninguna más. Si Power BI agregó alguna por su cuenta (detecta
   relaciones al cargar datos), bórrala.
5. Haz el **paso 7**: pon los filtros como dice `valores_esperados.csv` y compara las tarjetas. Si coinciden, el
   informe está bien.

Qué hay en cada carpeta:

- `mantenimiento_planta.SemanticModel\definition\` es el **modelo** en TMDL: un archivo por tabla con sus columnas,
  sus tipos y su consulta de Power Query, `relationships.tmdl` con las relaciones y `tables\Medidas.tmdl` con las
  medidas, cada una con el formato del paso 4 y el comentario de `medidas.dax` como descripción.
- `mantenimiento_planta.Report\definition\` es el **informe** en PBIR: un `page.json` por página y un `visual.json` por
  visual, con su posición, sus campos y sus filtros.
- Son archivos de texto: en git se ve qué cambió en una medida o en un visual, cosa que un `.pbix` no deja ver.

`python scripts\pbip.py` revisa el proyecto sin Power BI: valida cada JSON contra los esquemas que publica Microsoft y
comprueba que exista cada tabla, columna y medida que usan las medidas y los visuales, que cada consulta lea su CSV y
que sus valores conviertan al tipo declarado, y que ningún visual se salga de la página ni tape a otro. Las mismas
revisiones corren en las pruebas (`tests/test_pbip.py`). Lo que no pueden comprobar es que el motor de Power BI calcule
lo esperado: para eso es el paso 7.

`python scripts\run_pipeline.py` no toca el proyecto: si los datos cambian, te avisa y lo escribes de nuevo con
`python scripts\pbip.py`.

Si guardas en Power BI Desktop, aunque no hayas cambiado nada, Desktop reescribe parte de estos archivos y
`tests/test_pbip.py` lo nota. Desde ese momento `python scripts\pbip.py` no escribe encima de lo que guardó Desktop, salvo
que le agregues `--forzar`. Si quieres conservar un cambio, llévalo a `src/pma/powerbi_pbip.py`. Antes de subir el
repositorio, deja el proyecto como lo escribe el código y con la carpeta por defecto:
`python scripts\pbip.py --forzar --carpeta C:\datos\plant-maintenance-analytics\exports\powerbi` (o, si ya lo tienes
en git, `git restore "powerbi/mantenimiento_planta.*"`, que no toca el resto de `powerbi/`). La ruta de tu computador no
debe llegar al repositorio. Desktop también deja archivos propios, como `diagramLayout.json` (la disposición de la vista
de modelo): no estorban, y puedes subirlos o borrarlos.

Lo que cambia frente a las maquetas, a propósito:

- **Pareto del costo.** Muestra todas las máquinas, de la más costosa a la menos costosa, sin el filtro Top 10 de la
  maqueta: la nota de la página 2, en el paso 6, explica por qué. El acumulado sale al pasar el mouse por cada barra.
- **Cumplimiento del preventivo por mes.** Compara Inyección con Estampado, como pide la tabla de la página 3. La
  maqueta compara Inyección con la planta, y eso necesita una medida que no está en el kit.
- **Tarjetas de la página 3.** Son tres. Las otras dos de la maqueta (abiertas hace más de 90 días y problemas
  reparados) no tienen medida en el kit.
- **Máquina y componente más costosos.** Tiene las columnas que pide el paso 6 (costo de las órdenes y producción
  perdida, en pesos) en lugar de horas de paro y costo total en millones. Como en la maqueta, deja fuera la máquina
  desconocida y los componentes «No aplica» y «Sin clasificar», y ordena por producción perdida.
- **Indicadores sin limpiar y con el modelo limpio.** Los seis indicadores de la maqueta, con una columna más (el valor
  verdadero del simulador) y un decimal en todas las filas: el costo sale en pesos, no en millones.
- **Problemas de datos más frecuentes.** Las siete reglas que más filas afectan, sin R19 ni R21, como en la maqueta. El
  proyecto las deja fijas en el filtro del visual; `python scripts\pbip.py` las vuelve a elegir si cambian los datos.
- **Colores.** El naranja de resaltado de las maquetas no está aplicado: el tema pinta cada serie con su color.

## Camino B. Armarlo a mano (3 a 4 horas)

Los pasos 0 a 6. Al final, el paso 7 es el mismo para los dos caminos.

## Paso 0. Antes de empezar

1. Instala **Power BI Desktop** (gratis, desde Microsoft Store o desde la página de Microsoft). Funciona en Windows 10.
2. Ten el repositorio en una carpeta sin tildes ni espacios, por ejemplo `C:\datos\plant-maintenance-analytics`.
3. Abre `mockups/pagina_1_confiabilidad.png` en otra ventana: es la meta.

## Paso 1. Cargar los datos (30 minutos)

1. **Inicio > Transformar datos**. Se abre el editor de Power Query.
2. **Administrar parámetros > Nuevo parámetro**. Nombre `CarpetaDatos`, tipo *Texto*, valor actual: la ruta completa de
   la carpeta `exports\powerbi` de tu copia del repositorio. Sin barra al final.
3. Abre `consultas_M.pq` en el Bloc de notas. Para cada una de las 17 tablas:
   **Nuevo origen > Consulta en blanco > Editor avanzado**, pega el bloque (desde `let` hasta `Tipos`) y cambia el
   nombre de la consulta por el del comentario: `dim_date`, `dim_asset`, `fct_work_orders`...
4. **Cerrar y aplicar**.

Por qué con parámetro: si mueves la carpeta o le pasas el archivo a otra persona, cambias la ruta en un solo sitio.

Por qué `"en-US"` en los tipos: los CSV usan punto decimal y fechas `AAAA-MM-DD`. Un Windows en español espera coma
decimal; sin esa referencia cultural, `2.75` se lee como texto o como 275.

Comprueba: en la vista de tabla, `fct_work_orders` debe tener 17.750 filas y `fct_asset_shift` 147.913.

## Paso 2. El modelo (30 minutos)

En la **vista de modelo**:

1. Borra las relaciones que Power BI haya adivinado solo y créalas a mano con `relaciones.csv`. Todas son
   **varios a uno**, con dirección de filtro **única**: la dimensión filtra a la tabla de hechos, nunca al revés.
2. Pon las cinco tablas de hechos en el centro y las dimensiones alrededor. Eso es el **modelo estrella**.
3. Tabla `dim_date`: clic derecho > **Marcar como tabla de fechas**, columna `date_day`.
4. En `dim_date`, selecciona `month_name_es` y usa **Ordenar por columna > month_number** (si no, los meses salen en
   orden alfabético: abril, agosto, diciembre).
5. Haz lo mismo con `dim_shift[shift_name_es]` ordenada por `sort_order` y `dim_order_type[order_type_name_es]`
   ordenada por `sort_order`.
6. Oculta en las tablas de hechos las columnas que son llaves (`asset_id`, `date_day`, `shift_id`, `component_id`...):
   clic derecho > **Ocultar en la vista de informe**. Así nadie filtra por la columna equivocada.

Las tres ideas que hay que poder explicar:

- **Grano.** `fct_work_orders` tiene una fila por orden; `fct_asset_shift`, una fila por máquina y turno programado.
  Son granos distintos y por eso son tablas distintas.
- **Dimensiones compartidas.** Las dos tablas se filtran con las mismas `dim_date` y `dim_asset`. Por eso se puede
  dividir horas de una tabla entre fallas de la otra: el MTBF.
- **Miembros desconocidos.** La máquina `DESCONOCIDO` y el componente `SIN_CLASIFICAR` existen en las dimensiones para
  que ninguna orden quede sin relación. Su plata cuenta en el total de la planta.

## Paso 3. Las medidas (30 minutos)

1. **Inicio > Especificar datos**, nombre de la tabla `Medidas`, **Cargar**.
2. Abre la **vista de consultas DAX** (el cuarto icono de la barra izquierda).
3. Pega todo `medidas.dax` y pulsa **Ejecutar**. Abajo aparece una fila con los indicadores de la planta.
4. Compara esa fila con la columna *Sin filtros* de `valores_esperados.csv`. Si coincide, pulsa
   **Actualizar modelo con cambios**: las 37 medidas quedan creadas en la tabla `Medidas`.
5. Oculta la columna vacía de la tabla `Medidas`.

Si tu versión no tiene la vista de consultas DAX: crea cada medida con **Nueva medida** y copia lo que va después del
signo igual. Es más lento y sirve igual.

Documentación de Microsoft sobre esta vista: <https://learn.microsoft.com/power-bi/transform-model/dax-query-view>

## Paso 4. Formatos

Selecciona cada medida y elige el formato en la cinta **Herramientas de medición**.

| Medidas | Formato |
|---|---|
| Disponibilidad, Tiempo perdido por mantenimiento, % fallas repetidas, % trabajo reactivo, Cumplimiento del preventivo, % acumulado del costo, % del tiempo perdido | Porcentaje, 1 decimal |
| MTBF (h), MTBF 3 meses (h) | Número entero |
| MTTR (h), Mediana de reparación (h), Horas de producción perdidas por falla | Número, 1 decimal |
| Mediana de respuesta (min) | Número entero |
| Fallas por 1.000 h | Número, 2 decimales |
| Todas las de costo | Moneda o número entero con separador de miles |
| Órdenes, Fallas, horas y conteos | Número entero con separador de miles |

Para mostrar los costos en millones en una tarjeta: selecciona la tarjeta y en **Formato > Valor de la llamada >
Mostrar unidades** elige *Millones*.

## Paso 5. El tema

**Ver > Temas > Buscar temas** y elige `tema_pma.json`. Trae los colores de las gráficas de este proyecto: azul para la
serie principal, naranja para lo que se quiere resaltar y gris para el contexto.

## Paso 6. Las páginas (2 horas)

Lienzo 16:9. Cada página tiene la misma estructura: título, segmentadores arriba a la derecha, una fila de tarjetas y
cuatro visuales.

### Página 1 · Confiabilidad de la planta

Maqueta: `mockups/pagina_1_confiabilidad.png`

| Visual | Tipo | Campos |
|---|---|---|
| Segmentadores | Segmentación (lista desplegable) | `dim_date[year_number]`, `dim_asset[area_name_es]`, `dim_asset[criticality]` |
| Seis tarjetas | Tarjeta | Disponibilidad · MTBF (h) · MTTR (h) · Fallas · Horas de paro no programado · Cumplimiento del preventivo |
| MTBF, promedio móvil de 3 meses | Gráfico de líneas | Eje X: `dim_date[month_start]` · Eje Y: MTBF 3 meses (h) |
| Tiempo perdido por mantenimiento, por área | Barras agrupadas | Eje Y: `dim_asset[area_name_es]` · Eje X: Tiempo perdido por mantenimiento |
| Fallas por sistema | Barras agrupadas | Eje Y: `dim_component[system_name_es]` · Eje X: Fallas |
| Indicadores por clase de máquina | Tabla | `dim_asset[class_name_es]`, Fallas, MTBF (h), MTTR (h), Disponibilidad |

En *Fallas por sistema* agrega un filtro de visual: `dim_component[system_id]` distinto de `ND` y de `NA`. En
*Indicadores por clase de máquina*, `dim_asset[asset_id]` distinto de `DESCONOCIDO` (si no, sale una fila «Sin clase»).

### Página 2 · Costos y malos actores

Maqueta: `mockups/pagina_2_costos.png`

| Visual | Tipo | Campos |
|---|---|---|
| Segmentadores | Segmentación | `dim_date[year_number]`, `dim_asset[area_name_es]`, `dim_asset[class_name_es]` |
| Cinco tarjetas | Tarjeta | Costo total de las fallas · Costo de mantenimiento · Producción perdida · % trabajo reactivo · Costo por hora operada |
| Pareto del costo por máquina | Barras agrupadas | Eje Y: `dim_asset[asset_id]` · Eje X: Costo total de las fallas · Información sobre herramientas: % acumulado del costo · Orden: de mayor a menor costo, sin filtro Top 10 (ver abajo) |
| Costo de mantenimiento por mes | Columnas apiladas | Eje X: `dim_date[month_start]` · Eje Y: Costo de repuestos, Costo de mano de obra, Costo de servicios externos |
| Fallas y horas de paro por máquina | Dispersión | Valores: `dim_asset[asset_id]` · Eje X: Fallas · Eje Y: Horas de paro no programado · Tamaño: Costo total de las fallas |
| Máquina y componente más costosos | Tabla | `dim_asset[asset_id]`, `dim_component[component_name_es]`, Fallas, Costo de las órdenes, Producción perdida |

En el Pareto y en la dispersión agrega el filtro `dim_asset[asset_id]` distinto de `DESCONOCIDO`. En la tabla de
máquina y componente, ese mismo filtro y `dim_component[component_id]` distinto de `NO_APLICA` y de `SIN_CLASIFICAR`, y
ordénala por Producción perdida: si no, la encabezan órdenes preventivas, que no tienen componente.

Por qué el Pareto no lleva filtro Top 10, aunque la maqueta muestre diez máquinas: un filtro Top N del visual también
recorta lo que ve `ALLSELECTED`, así que `% acumulado del costo` calcularía el acumulado sobre esas diez y llegaría a
100 % en la décima. Con todas las máquinas ordenadas de mayor a menor, las diez primeras barras son las de la maqueta y
el acumulado es sobre toda la planta: 41 % en la décima.

Ojo con una decisión del modelo: cuando el visual corta por **componente**, usa `Costo de las órdenes` y no
`Costo de mantenimiento`. La segunda suma los repuestos sin orden, que no pertenecen a ningún componente.

### Página 3 · Preventivo, pendientes y calidad de los datos

Maqueta: `mockups/pagina_3_preventivo_y_calidad.png`

| Visual | Tipo | Campos |
|---|---|---|
| Segmentadores | Segmentación | `dim_date[year_number]`, `dim_asset[area_name_es]`, `dim_pm_plan[plan_name_es]` |
| Tarjetas | Tarjeta | Cumplimiento del preventivo · Preventivos omitidos · Órdenes abiertas |
| Cumplimiento del preventivo por mes | Gráfico de líneas | Eje X: `dim_date[month_start]` · Eje Y: Cumplimiento del preventivo · Leyenda: `dim_asset[area_name_es]` (filtra Inyección y otra área) |
| Trabajo pendiente por semana | Gráfico de líneas | Eje X: `kpi_backlog_week[week_start]` · Eje Y: Órdenes pendientes · Leyenda: `kpi_backlog_week[work_group]` |
| Indicadores sin limpiar y limpios | Tabla | `dq_validation[metric_name]`, `naive_value`, `clean_value`, `true_value`, `naive_error_pct` |
| Problemas de datos más frecuentes | Barras agrupadas | Eje Y: `dq_rule_results[rule_name]` · Eje X: suma de `rows_affected` · Filtros: `rule_id` distinto de R19 y de R21, y Top 7 por suma de `rows_affected` |

La historia de esta página se ve al elegir **Inyección** en el segmentador de área: el cumplimiento cae entre junio y
septiembre de 2025.

R19 y R21 quedan fuera de los problemas de datos porque no son errores que el modelo repare: son la conciliación entre
producción y mantenimiento (ver `docs/CALIDAD_DE_DATOS.md`). En la tabla de indicadores, filtra `dq_validation[metric_id]`
a los seis de la maqueta: `failures`, `mttr_hours`, `unplanned_downtime_hours`, `mtbf_hours`, `availability` y
`maintenance_cost`.

## Paso 7. Comprobar (los dos caminos)

`valores_esperados.csv` tiene 17 medidas para cinco combinaciones de filtros. Pon los segmentadores como dice la
columna `filtros` y compara las tarjetas. Para la máquina no hay segmentador: en el panel **Filtros**, arrastra
`dim_asset[asset_id]` a **Filtros en esta página** y elige `PH-07` (después quita ese filtro).

| Filtros | Fallas | Disponibilidad | MTBF (h) | MTTR (h) |
|---|---|---|---|---|
| Sin filtros | 4.193 | 97,64 % | 275,5 | 5,36 |
| Año = 2025 | 1.566 | 97,41 % | 260,7 | 5,97 |
| Área = Inyección | 963 | 96,43 % | 188,7 | 5,65 |
| Máquina = PH-07 | 105 | 96,11 % | 179,3 | 6,27 |

Si un número no coincide, casi siempre es una de estas tres cosas:

1. **Una relación quedó mal** (en ambas direcciones, o inactiva). Revisa la vista de modelo.
2. **Un tipo de dato quedó como texto**. Revisa que usaste `"en-US"` al asignar tipos.
3. **Promediaste una razón**. El MTBF de la planta no es el promedio de los MTBF de las máquinas: es la suma de las horas
   entre la suma de las fallas.

## Paso 8. Publicarlo en el portafolio

- El repositorio ya tiene el informe como proyecto (`mantenimiento_planta.pbip`). Si armaste el tuyo a mano (camino B),
  ese `.pbix` es tu práctica: no hace falta subirlo.
- Exporta cada página a PNG o a PDF (**Archivo > Exportar**) y agrégalas al README.
- Graba un video de un minuto usando los segmentadores: en LinkedIn rinde más que una imagen.
- Con una cuenta de trabajo o de estudio puedes publicar en el servicio de Power BI. *Publicar en la web* depende de que
  el administrador de esa cuenta lo permita y deja el informe abierto a cualquiera: sirve aquí porque los datos son
  simulados, nunca con datos de una empresa.

## Lo que puedes decir en una entrevista

- "Modelé cinco tablas de hechos con granos distintos y nueve dimensiones compartidas."
- "El MTBF lo calculo como una razón de sumas entre dos tablas de hechos, no como un promedio."
- "El promedio móvil usa `DATESINPERIOD` sobre una tabla de fechas marcada."
- "El Pareto acumulado usa `ALLSELECTED` para respetar los segmentadores."
- "Valido el informe contra valores esperados que salen del modelo en SQL."
- "El informe está guardado como proyecto de Power BI: el modelo en TMDL y las páginas en PBIR. Son archivos de texto
  que se revisan en git, y una prueba los valida contra los esquemas de Microsoft."
