# Calidad de datos

Generado por `python -m pma validate`. Tiene dos partes: qué traían mal los archivos y qué hizo el modelo con cada problema, y qué tan cerca queda el resultado de la verdad.

## 1. Reglas de calidad

Cada regla vive en un modelo de dbt (`transform/models`) y deja una marca en la tabla limpia (por ejemplo `is_dates_swapped` o `finish_source`), así que un dato corregido nunca se confunde con uno original. El conteo lo hace el propio modelo en `marts.dq_rule_results`.

| Regla | Fuente | Qué detecta | Qué se hace | Revisadas | Afectadas | Reparadas | Sin resolver |
|---|---|---|---|---|---|---|---|
| R01 | Órdenes de trabajo | Filas que no son órdenes | Se descarta el pie de página del reporte ('Total registros'). | 17.964 | 1 | 1 | 0 |
| R02 | Órdenes de trabajo | Órdenes duplicadas | Se conserva una fila por orden: la cerrada y con fecha de fin tiene prioridad. | 17.963 | 213 | 213 | 0 |
| R03 | Órdenes de trabajo | Código de equipo con otro formato | Se normaliza a XX-00 (mayúsculas, guion y dos dígitos). | 17.750 | 716 | 716 | 0 |
| R04 | Órdenes de trabajo | Equipo escrito por nombre | Se resuelve con la tabla de alias de equipos. | 17.750 | 153 | 153 | 0 |
| R05 | Órdenes de trabajo | Equipo no identificable | La orden se conserva con equipo DESCONOCIDO: suma en costos, no en indicadores por equipo. | 17.750 | 73 | 0 | 73 |
| R06 | Órdenes de trabajo | Fechas de inicio y fin invertidas | Se intercambian. | 17.750 | 129 | 129 | 0 |
| R07 | Órdenes de trabajo | Fecha de fin con el año equivocado | Se resta un año cuando la duración supera 300 días y al corregir sigue siendo válida. | 17.750 | 60 | 60 | 0 |
| R08 | Órdenes de trabajo | Orden cerrada sin fecha de fin | Se imputa con el fin del paro de producción asociado o con inicio + horas hombre / técnicos. | 17.141 | 263 | 263 | 0 |
| R09 | Órdenes de trabajo | Correctivo sin componente | Se infiere por palabras clave de la descripción; si no hay coincidencia queda SIN_CLASIFICAR. | 6.671 | 758 | 689 | 69 |
| R10 | Órdenes de trabajo | Correctivo sin modo de falla | Se infiere por palabras clave de la descripción; si no hay coincidencia queda SIN_CLASIFICAR. | 6.671 | 758 | 691 | 67 |
| R11 | Órdenes de trabajo | Emergencia registrada como preventivo | Se reclasifica: un preventivo sin plan y con fecha de reporte es un correctivo. | 17.750 | 82 | 82 | 0 |
| R12 | Órdenes de trabajo | Nombre de técnico con variantes | Se resuelve con la tabla de alias de técnicos. | 17.143 | 3.986 | 3.986 | 0 |
| R13 | Órdenes de trabajo | Horas hombre en otro formato | Se convierten a horas decimales ('2h30', '150 min', '2:30'). | 17.750 | 1.036 | 1.036 | 0 |
| R14 | Consumo de repuestos | Líneas de repuestos duplicadas | Se elimina la copia exacta (misma orden, repuesto, fecha y cantidad). | 11.555 | 199 | 199 | 0 |
| R15 | Consumo de repuestos | Devoluciones al almacén | Se netean contra la salida de la misma orden y repuesto. | 11.555 | 126 | 121 | 5 |
| R16 | Consumo de repuestos | Número de orden mal escrito | Se normaliza (mayúsculas, guiones y seis dígitos). | 11.555 | 165 | 165 | 0 |
| R17 | Consumo de repuestos | Salida sin orden o con orden inexistente | El costo se conserva como 'sin orden': suma en el total de la planta, no en un equipo. | 11.235 | 548 | 0 | 548 |
| R18 | Paros de producción | Paros duplicados | Se elimina la copia exacta. | 42.174 | 403 | 403 | 0 |
| R19 | Paros de producción | Paro de mantenimiento sin orden de trabajo | Se reporta en la conciliación entre producción y mantenimiento. | 6.053 | 28 | 0 | 28 |
| R20 | Equipos | Equipos duplicados o sin criticidad | Se conserva la primera fila de cada código; la criticidad vacía queda como ND. | 76 | 6 | 3 | 3 |
| R21 | Órdenes de trabajo | Orden con paro de máquina sin registro en producción | Se reporta en la conciliación entre producción y mantenimiento. | 6.707 | 478 | 0 | 478 |

![Reglas de calidad](../outputs/figures/14_reglas_de_calidad.png)

### Lo que queda sin resolver

- **R05, equipo no identificable.** La orden dice `N/A`, `VARIOS` o un código que no existe. Se conserva con el equipo `DESCONOCIDO`: su costo cuenta para la planta, no para una máquina.
- **R09 y R10, sin clasificar.** Descripciones como *se repara falla y queda operando* no dicen qué falló. La consulta 12 las lista para devolverlas a los supervisores.
- **R17, repuestos sin orden.** La salida de almacén no tiene orden o tiene una que no existe. El dinero cuenta para la planta, no para una máquina.
- **R19 y R21, producción contra mantenimiento.** No son errores que el modelo repare: son la lista de paros sin orden y de órdenes sin paro para conciliar entre las dos áreas.

## 2. Qué habría pasado sin limpiar

*Sin limpiar* = los tres archivos apilados y leídos como vienen: copias contadas dos veces, tipos de orden como se registraron, fechas como se digitaron y paros medidos por reloj. *Verdad* = lo que realmente pasó en la planta simulada (`data/truth`), que el modelo nunca lee.

| Indicador | Unidad | Sin limpiar | Limpio | Verdad | Error sin limpiar | Error limpio |
|---|---|---|---|---|---|---|
| Órdenes de trabajo | órdenes | 17.963 | 17.750 | 17.750 | 1,2 % | 0,00 % |
| Fallas con paro de máquina | fallas | 4.157 | 4.193 | 4.193 | -0,9 % | 0,00 % |
| MTTR (tiempo medio de reparación) | h | 41,6 | 5,4 | 5,4 | 674,6 % | -0,22 % |
| Horas de paro no programado | h | 178.795 | 22.002 | 22.339 | 700,4 % | -1,51 % |
| MTBF (tiempo medio entre fallas) | h | 241,6 | 275,5 | 275,5 | -12,3 % | 0,03 % |
| Disponibilidad | % | 84,9 | 97,6 | 97,6 | -13,0 % | 0,03 % |
| Costo de mantenimiento | M COP | 5.734 | 5.643 | 5.640 | 1,7 % | 0,06 % |
| Cumplimiento del preventivo | % |  | 82,8 | 82,8 |  | 0,00 % |

![Sin limpiar contra limpio](../outputs/figures/15_sin_limpiar_vs_limpio.png)

El paro no programado limpio queda un poco por debajo de la verdad por dos razones que no son errores del modelo: el CMMS registra la hora del reporte, que llega unos minutos después de la falla, y las órdenes sin equipo identificable no se pueden asignar a ninguna máquina.

## 3. Orden por orden

| Qué se compara | Órdenes | Correctas | Acierto |
|---|---|---|---|
| Tipo de orden | 17.750 | 17.750 | 100,00 % |
| Equipo (órdenes con equipo resuelto) | 17.677 | 17.677 | 100,00 % |
| Técnico (órdenes con técnico) | 17.143 | 17.143 | 100,00 % |
| Componente: todos los correctivos | 6.671 | 6.564 | 98,40 % |
| Componente: registrado en el CMMS | 5.913 | 5.913 | 100,00 % |
| Componente: inferido de la descripción | 689 | 651 | 94,48 % |
| Modo de falla: todos los correctivos | 6.671 | 6.570 | 98,49 % |
| Modo de falla: inferido de la descripción | 691 | 657 | 95,08 % |
| Fecha de inicio (± 1 min) | 17.143 | 17.143 | 100,00 % |
| Fecha de fin (± 1 min) | 17.141 | 17.076 | 99,62 % |
| Fecha de fin imputada (± 30 min) | 263 | 262 | 99,62 % |

El componente inferido de la descripción no acierta siempre: en el 5 % de los correctivos el técnico describe otro componente distinto del que codificó (vio saltar la protección del motor y el daño era del contactor). Es la misma cifra que da comparar el diccionario contra los componentes que sí están registrados, una revisión que se puede hacer en una planta real sin tener la verdad.

## 4. Por máquina y por mes

En 2.465 combinaciones de máquina y mes, el número de fallas coincide exactamente en el 99,3 % y con diferencia de una como máximo en el 100,0 %. Las horas de paro no programado tienen un error absoluto medio de 0,14 horas por máquina y mes (correlación de 0,9989).

| Clase | Fallas (limpio) | Fallas (verdad) | MTBF limpio (h) | MTBF verdad (h) | Error del MTBF | Disponibilidad limpia | Disponibilidad verdad |
|---|---|---|---|---|---|---|---|
| BT | 244 | 245 | 423 | 421 | 0,43 % | 98,78 % | 98,77 % |
| CA | 55 | 56 | 703 | 690 | 1,84 % | 98,72 % | 98,70 % |
| CH | 130 | 130 | 442 | 442 | 0,01 % | 97,87 % | 97,86 % |
| CN | 400 | 402 | 255 | 254 | 0,53 % | 97,65 % | 97,62 % |
| CO | 211 | 211 | 366 | 366 | 0,02 % | 98,63 % | 98,61 % |
| CP | 71 | 72 | 330 | 325 | 1,43 % | 98,23 % | 98,21 % |
| HO | 101 | 102 | 347 | 344 | 1,01 % | 98,08 % | 98,06 % |
| IN | 963 | 966 | 189 | 188 | 0,35 % | 96,43 % | 96,39 % |
| LV | 49 | 50 | 481 | 471 | 2,06 % | 98,88 % | 98,86 % |
| MC | 140 | 140 | 369 | 369 | 0,02 % | 98,81 % | 98,79 % |
| PG | 182 | 183 | 316 | 314 | 0,57 % | 97,91 % | 97,89 % |
| PH | 932 | 935 | 204 | 203 | 0,39 % | 96,98 % | 96,91 % |
| RS | 164 | 164 | 312 | 311 | 0,02 % | 97,82 % | 97,80 % |
| TE | 42 | 42 | 925 | 925 | 0,01 % | 99,22 % | 99,21 % |
| TO | 148 | 149 | 342 | 340 | 0,70 % | 97,03 % | 97,00 % |
| TR | 344 | 346 | 213 | 212 | 0,61 % | 96,67 % | 96,63 % |

## 5. Errores sembrados y errores encontrados

El simulador anota cada error que introduce (`data/truth/injected_errors.csv`). Al lado, lo que encontró cada regla.

| Regla | Problema | Sembrados | Encontrados | Diferencia |
|---|---|---|---|---|
| R02 | Órdenes duplicadas | 213 | 213 | +0 |
| R03 | Equipo con otro formato o por nombre (R03 + R04) | 874 | 869 | -5 |
| R05 | Equipo no identificable | 73 | 73 | +0 |
| R06 | Fechas invertidas | 129 | 129 | +0 |
| R07 | Año equivocado en la fecha de fin | 60 | 60 | +0 |
| R08 | Orden cerrada sin fecha de fin | 263 | 263 | +0 |
| R09 | Correctivo sin componente | 758 | 758 | +0 |
| R11 | Emergencia registrada como preventivo | 82 | 82 | +0 |
| R13 | Horas hombre en otro formato | 1.036 | 1.036 | +0 |
| R14 | Líneas de repuestos duplicadas | 209 | 199 | -10 |
| R15 | Devoluciones al almacén | 126 | 126 | +0 |
| R16 | Número de orden mal escrito (reparable) | 159 | 165 | +6 |
| R17 | Salida sin orden o con orden inexistente | 533 | 548 | +15 |
| R18 | Paros duplicados | 403 | 403 | +0 |

Las diferencias tienen explicación:

- **R03 + R04, menos encontrados.** Una de las variantes sembradas quita el cero inicial (`PH-07` pasa a `PH-7`). En `PH-10` o `IN-10` no hay cero que quitar: el código queda igual y no hay nada que detectar.
- **R14, menos encontradas.** Son copias de salidas sin orden. Sin el número de orden, una copia no se distingue de dos salidas reales del mismo repuesto el mismo día, así que se dejan.
- **R16 y R17, más encontradas.** El simulador anota el error una vez por salida, pero esa salida puede traer además una devolución o una copia, y el número mal escrito o vacío aparece en dos líneas.

## 6. Qué no demuestra esta validación

Los datos son simulados y el diccionario de palabras clave sale del mismo vocabulario que usa el simulador, así que estos aciertos son un techo. En una planta real el diccionario se construye leyendo las descripciones que no coinciden (consulta 12), la regla R11 sería una heurística con falsos positivos y no habría una verdad contra la cual medir: quedarían las pruebas de dbt, la conciliación con producción y la revisión con la gente de mantenimiento.
