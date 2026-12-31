# El simulador: de dónde salen los datos

Los datos de este repositorio no son de ninguna empresa. Los genera `src/pma/simulate/` a partir de
`config/plant.yaml`. Hay dos razones para hacerlo así:

1. **Los datos de una empresa son de la empresa.** Un portafolio público no puede llevar órdenes de trabajo reales.
2. **Un simulador conoce la verdad.** Guarda lo que realmente pasó (`data/truth/`) y después lo ensucia
   (`data/raw/`). Así se puede medir cuánto recupera la limpieza, en lugar de suponer que funciona.

## Cómo se construye la planta

| Pieza | Cómo se simula | Dónde se configura |
|---|---|---|
| Calendario | Tres turnos de 8 horas; cada área trabaja los turnos y días que se indican; festivos de Colombia; parada de fin de año del 23 de diciembre al 5 de enero | `shifts`, `areas`, `shutdown` |
| Máquinas | 73 máquinas de 16 clases en 7 áreas, con criticidad A, B o C y un costo por hora de paro | `asset_classes`, `areas` |
| Componentes | 29 componentes en 6 sistemas. Cada uno tiene una vida Weibull en **horas de operación**: `eta` (vida característica) y `beta` (forma; mayor que 1 = desgaste) | `components`, `asset_classes.*.components` |
| Fallas | En cada tramo de operación se calcula la probabilidad de falla de cada componente con su edad; falla el primero que le toque. Después de la reparación ese componente queda nuevo | `engine.py`, método `run` |
| Diferencias entre gemelas | Cada máquina tiene un factor propio (lognormal) y pierde vida con la edad | `calibration` |
| Reparación | Tiempo de respuesta, tiempo de trabajo (lognormal por componente), espera por repuestos cuando no hay en almacén, servicio externo ocasional | `response`, `components.*.repair`, `stock`, `external_service` |
| Personal | Tres cuadrillas que rotan cada semana por los tres turnos; mecánicos y electricistas en todas; instrumentistas solo de día, de lunes a viernes; domingos y festivos sin cuadrilla salvo máquinas críticas | `labour.crews` |
| Preventivo | Cuatro planes (quincenal, mensual, trimestral, anual). Hacerlo quita parte de la edad acumulada de los componentes que se desgastan (*mantenimiento imperfecto*). Omitirlo acorta la vida de todos los componentes de esa máquina hasta el siguiente preventivo | `asset_classes.*.pm`, `pm_compliance` |
| Predictivo | Ruta mensual en máquinas A y B que a veces detecta un componente gastado y genera un correctivo programado | `predictive` |
| Costos | Tarifa por hora según especialidad, recargo en domingos y festivos, catálogo de 91 repuestos, inflación anual | `labour`, `catalog.py`, `inflation_per_year` |

Lo que el simulador guarda como verdad: cada orden con sus horas reales, cada intervalo de paro y las horas
programadas, de paro y de operación de cada máquina por mes.

## Patrones sembrados

Son la razón de ser del análisis: si la limpieza y las consultas funcionan, deben encontrarlos sin conocerlos.

| Patrón | Qué se sembró | Dónde aparece | Lo encontró |
|---|---|---|---|
| Malos actores | Cuatro combinaciones de máquina y sistema con la vida reducida: IN-04 control (×0,45), BT-05 mecánico (×0,55), CO-02 mecánico (×0,40), PH-07 hidráulico (×0,38) | Consulta 03 | Sí: las tres primeras salen entre las doce más alejadas de su clase |
| Rediseño que funciona | PH-07 hidráulico pasa de ×0,38 a ×1,30 el 15 de marzo de 2026 | Consulta 07 | Sí: baja 79 % y el grupo de control no mejora |
| Preventivo abandonado | Inyección, junio a septiembre de 2025: 35 % a tiempo y 45 % omitido | Consulta 05 | Sí: las fallas suben 37 % entre julio y noviembre |
| Sin repuestos | Hidráulicos, marzo a mayo de 2025: 38 % de las reparaciones sin repuesto en almacén | Consulta 06 | Sí: 22 % de esperas largas contra 7 % |
| Reparaciones que no duran | 35 % de las reparaciones de mangueras vuelve a fallar entre 4 y 90 horas de operación después | Consulta 08 | Sí: 31 % de fallas repetidas contra 5 % |
| Turno de noche | El tiempo de respuesta se multiplica por 1,9 y el de reparación por 1,15 | Consulta 04 | Sí: mediana de 42 minutos contra 23 |
| Sin instrumentista | Resulta de la configuración de las cuadrillas, no de un parámetro aparte | Consulta 18 | Sí: 7,3 horas perdidas por falla en la tarde contra 3,9 en la mañana |
| Órdenes olvidadas | 4,5 % de los correctivos menores nunca se cierra | Consulta 10 | Sí: 97 correctivos abiertos hace más de 90 días |

Las máquinas con más fallas no son todas sembradas: PH-04 e IN-09 salen arriba solo por el factor propio de cada
máquina. Es intencional. En una planta real también hay limones que nadie planeó.

## Errores sembrados

`src/pma/simulate/dirty.py` convierte la verdad en tres archivos de órdenes con formatos distintos y les mete estos
errores. Las tasas están en `config/plant.yaml`, sección `dirty`.

| Error | Tasa | Regla que lo atiende |
|---|---|---|
| Orden repetida (copia exacta o foto vieja) | 1,2 % | R02 |
| Código de equipo en otro formato o escrito por nombre | 5 % | R03, R04 |
| Equipo no identificable (`N/A`, `VARIOS`) | 0,4 % | R05 |
| Fechas de inicio y fin invertidas | 0,8 % | R06 |
| Año equivocado en la fecha de fin | 0,3 % | R07 |
| Orden cerrada sin fecha de fin | 1,5 % | R08 |
| Correctivo sin componente | 12 % | R09, R10 |
| Descripción genérica | 8 % | Queda sin clasificar |
| La descripción nombra otro componente | 5 % | Hace fallar la inferencia: por eso no acierta el 100 % |
| Error de digitación en la descripción | 10 % | A veces rompe la palabra clave |
| Emergencia registrada como preventivo | 2 % | R11 |
| Nombre del técnico con variantes | 25 % | R12 |
| Horas hombre en otro formato | 6 % | R13 |
| Repuestos: sin orden 4 %, orden mal escrita 2 %, línea repetida 1,5 %, devolución 1 % | | R14 a R17 |
| Paros de producción: no anotados 7 %, mal codificados 5 %, repetidos 1 % | | R18, R19, R21 |

Cada error que se introduce queda anotado en `data/truth/injected_errors.csv`. Con eso se compara lo sembrado contra
lo que encontró cada regla ([CALIDAD_DE_DATOS.md](CALIDAD_DE_DATOS.md), sección 5).

## Lo que no es realista

- **Las vidas Weibull y sus parámetros son supuestos.** Dan cifras creíbles para una planta de autopartes (una falla
  cada 190 a 930 horas de operación según la clase), no las de una planta concreta.
- **El diccionario de palabras clave sale del mismo vocabulario del simulador.** El acierto de la clasificación (98 %)
  es un techo. En una planta real el diccionario se arma leyendo lo que no coincide.
- **La regla R11 aquí no se equivoca.** En datos reales sería una heurística con falsos positivos.
- **El costo por hora de paro** supone que toda hora parada es producción perdida.
- **No hay estacionalidad de la demanda, ni cambios de producto, ni rotación de personal.**

## Cambiar la planta

```powershell
# edita config/plant.yaml (por ejemplo, sube stories.poor_repairs.probability a 0.5)
python scripts\run_pipeline.py --simulate
pytest -q
```

Al regenerar cambian todos los números. Las pruebas `test_readme_quotes_the_current_numbers` y
`test_the_power_bi_guide_quotes_the_expected_values` te dicen qué cifra del README o de la guía quedó vieja.

La semilla (`seed`) hace reproducible la simulación: al regenerar, todos los archivos salen idénticos byte a byte.
También `equipos.xlsx`: un archivo de Excel guarda la hora en que se creó, y el simulador la fija para que no cambie
en cada corrida. Entre versiones de NumPy o entre sistemas operativos pueden cambiar los últimos decimales de un
cálculo, así que los archivos de `data/raw` y `data/truth` que están en el repositorio son la referencia.
