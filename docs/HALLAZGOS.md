# Hallazgos

Generado por `python -m pma report` con los datos del repositorio. La planta es ficticia y los datos son simulados: los patrones que aparecen aquí se sembraron a propósito en el simulador ([SIMULADOR.md](SIMULADOR.md)) y el análisis los recupera sin conocerlos.

## La planta en cifras

| Indicador | Valor |
|---|---|
| Máquinas | 73 |
| Órdenes de trabajo | 17.750 en 2,8 años |
| Fallas con paro de máquina | 4.193 (1.480 al año) |
| Disponibilidad | 97,6 % |
| MTBF | 276 horas de operación |
| MTTR | 5,4 horas (mediana: 1,6) |
| Costo de mantenimiento | 1.992 millones de COP al año |
| Producción perdida por fallas | 9.208 millones de COP al año |
| Trabajo reactivo | 30 % de las horas hombre |

## En una frase cada uno

1. 33 de las 73 máquinas concentran el 80 % del costo de las fallas; las 15 primeras, el 53 %.
2. En inyección, el cumplimiento del preventivo cayó hasta 13 % entre junio y septiembre de 2025. Entre julio y noviembre de 2025 las fallas subieron 37 %: unas 53 fallas de más, cerca de 384 millones de COP.
3. Entre marzo y mayo de 2025, el 22 % de las reparaciones hidráulicas esperó más de 8 horas (el 7 % el resto del tiempo). Cada falla perdió 12,1 horas de producción en lugar de 5,1.
4. El 31 % de las fallas de mangueras y racores se repite antes de 7 días; en los demás componentes, el 5 %. Esas repeticiones costaron 481 millones de COP.
5. El rediseño de sellos de la prensa PH-07 bajó sus fallas hidráulicas 79 %, de 4,29 a 0,92 por cada 1.000 horas. Las otras nueve prensas, que no tuvieron el cambio, no bajaron (de 2,16 a 2,72).
6. Una falla de instrumentación pierde 3,9 horas de producción en la mañana y 7,3 en la tarde: los instrumentistas solo trabajan en la mañana. Son unas 655 horas de producción al año.
7. Sin limpiar los datos, el MTTR sale en 41,6 horas en lugar de 5,4: bastan 60 órdenes con el año de cierre mal digitado.

## 1. Pocas máquinas concentran el costo

![1. Pocas máquinas concentran el costo](../outputs/figures/02_pareto_maquinas.png)

El costo de una falla tiene dos partes: lo que se gasta en repararla y la producción que se deja de hacer mientras la máquina está parada. En esta planta la segunda es 4,6 veces la primera, así que ordenar las máquinas solo por gasto de mantenimiento señala a las equivocadas.

Con las dos partes sumadas, 33 de las 73 máquinas explican el 80 % del costo y las 15 primeras el 53 %. Las cinco primeras son PH-04, CH-01, IN-04, IN-01, TR-02.

Qué haría: revisar cada mes las diez primeras de la lista con producción, y abrir análisis de causa raíz solo para ellas.

Consulta: [`sql/analysis/02_bad_actors_pareto.sql`](../sql/analysis/02_bad_actors_pareto.sql)

## 2. El preventivo que no se hace se paga después

![2. El preventivo que no se hace se paga después](../outputs/figures/05_preventivo_vs_fallas.png)

En el área de inyección el cumplimiento del preventivo mensual y trimestral estuvo por debajo del 60 % durante 4 meses (junio a septiembre de 2025) y llegó a 13 %.

Las fallas no subieron de inmediato. Entre julio y noviembre de 2025 la tasa pasó de 4,9 a 6,8 fallas por cada 1.000 horas de operación (37 % más) y volvió a su nivel cuando el plan se retomó. Son unas 53 fallas de más; a 7 millones de COP por falla, cerca de 384 millones de COP.

El cumplimiento del preventivo es un indicador adelantado: avisa uno o dos meses antes de que las fallas aparezcan. Qué haría: ponerle una alerta por área cuando baje del 75 %.

Simulador de costos: ahorro neto de 106 millones de COP al año y valor presente neto de 254 millones de COP en tres años con una tasa del 12 %; se paga desde el primer mes.

Consulta: [`sql/analysis/05_pm_compliance_vs_failures.sql`](../sql/analysis/05_pm_compliance_vs_failures.sql)

## 3. Reparaciones que esperan por repuestos

![3. Reparaciones que esperan por repuestos](../outputs/figures/06_espera_por_repuestos.png)

El CMMS no tiene un campo de espera. Se puede deducir: el tiempo de reloj de la reparación menos el tiempo de trabajo (horas hombre divididas entre el número de técnicos).

Entre marzo y mayo de 2025, el 22 % de las 77 reparaciones hidráulicas esperó más de 8 horas; el resto del periodo, el 7 %. Cada falla hidráulica perdió 12,1 horas de producción en lugar de 5,1.

Qué haría: definir stock de seguridad para los repuestos hidráulicos de entrega lenta que aparecen en las fallas más costosas (consulta 16).

Simulador de costos: ahorro neto de 272 millones de COP al año y valor presente neto de 593 millones de COP en tres años con una tasa del 12 %; la inversión se recupera en 2,6 meses.

Consulta: [`sql/analysis/06_waiting_for_parts.sql`](../sql/analysis/06_waiting_for_parts.sql)

## 4. Mangueras que vuelven a fallar

![4. Mangueras que vuelven a fallar](../outputs/figures/08_fallas_repetidas.png)

Una falla repetida es la del mismo componente, en la misma máquina, dentro de los 7 días siguientes a la reparación. En mangueras y racores pasa en el 31 % de las fallas (110 de 359); en los demás componentes, en el 5 %.

Esas repeticiones sumaron 441 horas de producción perdidas y 481 millones de COP. Cuando la reparación no dura, el problema está en el repuesto o en el método, no en la máquina.

Qué haría: revisar el prensado de las mangueras que se ensamblan en planta y comparar con mangueras certificadas del proveedor.

Simulador de costos: ahorro neto de 256 millones de COP al año y valor presente neto de 530 millones de COP en tres años con una tasa del 12 %; la inversión se recupera en 4,0 meses.

Consulta: [`sql/analysis/08_repeat_failures.sql`](../sql/analysis/08_repeat_failures.sql)

## 5. Una mejora que sí funcionó

![5. Una mejora que sí funcionó](../outputs/figures/07_antes_y_despues.png)

La prensa PH-07 tenía 4,29 fallas hidráulicas por cada 1.000 horas, 2,0 veces la tasa de sus gemelas. Después del rediseño del sistema de sellos (15 de marzo de 2026) tiene 0,92: 79 % menos.

Para saber si fue el rediseño o un periodo tranquilo se usa un grupo de control: las otras nueve prensas, que no tuvieron el cambio, pasaron de 2,16 a 2,72. No bajaron, así que la mejora es de la PH-07. Vale unos 165 millones de COP al año.

Qué haría: repetir el rediseño en las prensas con la misma falla y medirlo de la misma manera. Con siete meses de datos después del cambio la conclusión es firme en la dirección, no en la cifra exacta.

Consulta: [`sql/analysis/07_improvement_before_after.sql`](../sql/analysis/07_improvement_before_after.sql)

## 6. No hay instrumentista cuando se necesita

![6. No hay instrumentista cuando se necesita](../outputs/figures/18_cobertura_por_especialidad.png)

De noche la respuesta a una falla tarda 42 minutos (mediana) contra 23 en la mañana. Al separar por especialidad aparece la causa principal: los dos instrumentistas trabajan solo en el turno de la mañana, de lunes a viernes.

Una falla de instrumentación pierde 3,9 horas de producción en la mañana, 7,3 en la tarde y 6,9 en la noche. La diferencia suma unas 655 horas de producción al año.

Qué haría: cubrir tarde y noche con un instrumentista, o entrenar a los electricistas de turno en las fallas de control más frecuentes.

Simulador de costos: ahorro neto de 586 millones de COP al año y valor presente neto de 1.407 millones de COP en tres años con una tasa del 12 %; se paga desde el primer mes.

Consulta: [`sql/analysis/18_trade_coverage_by_shift.sql`](../sql/analysis/18_trade_coverage_by_shift.sql)

## 7. Los datos sucios cambian la respuesta

![7. Los datos sucios cambian la respuesta](../outputs/figures/15_sin_limpiar_vs_limpio.png)

Los archivos traían 9.675 filas con algún problema; 21 reglas los detectan y el modelo repara el 92 %. Cada reparación queda marcada en una columna, así que siempre se puede saber qué dato es original y cuál es corregido.

Con los archivos tal como llegan, el MTTR sale en 41,6 horas y la disponibilidad en 84,9 %. Con el modelo limpio son 5,4 horas y 97,6 %. La diferencia viene sobre todo de 60 órdenes con el año de cierre mal digitado: cada una suma 8.760 horas.

Como los datos son simulados, existe la verdad para comparar: 5,4 horas y 97,6 %. El modelo limpio queda a 1,5 % de las horas de paro verdaderas.

Lo que el modelo no puede reparar necesita a una persona: 73 órdenes sin equipo identificable, 548 salidas de repuestos sin orden válida y 69 correctivos con descripciones como 'se repara falla y queda operando'.

Consulta: [`sql/analysis/15_naive_vs_clean_kpis.sql`](../sql/analysis/15_naive_vs_clean_kpis.sql)

## 8. Otras cosas que dicen los datos

![8. Otras cosas que dicen los datos](../outputs/figures/17_tiempo_perdido_por_causa.png)

Mantenimiento explica el 53 % del tiempo perdido que registra producción; la causa individual más grande es 'cambio de referencia', con el 27 %.

Producción y mantenimiento no reportan lo mismo: el 7 % de las órdenes que pararon una máquina no tiene paro en la bitácora de producción, y producción cuenta 29 % más horas porque mide por reloj, incluye el arranque y no descuenta las horas sin programa.

Hay 110 correctivos abiertos y 97 llevan más de 90 días (mediana de 528 días). Lo más probable es que estén hechos y sin cerrar: inflan el pendiente y esconden las órdenes que sí necesitan atención.

Consulta: [`sql/analysis/17_lost_time_by_cause.sql`](../sql/analysis/17_lost_time_by_cause.sql)

## Qué vale la pena hacer

Casos evaluados con el simulador de costos (`src/pma/costsim.py`), tres años y tasa de descuento del 12 %. Los porcentajes de mejora son supuestos escritos para poder discutirlos; la línea base sale de los datos.

| Caso | Supuesto | Inversión | Costo anual | Ahorro neto anual | VPN a 3 años | Recuperación |
|---|---|---|---|---|---|---|
| Mangueras hidráulicas: prensadora certificada y control de ensamble | 30 % menos fallas | 85 M | 6 M | 256 M | 530 M | 4,0 meses |
| Stock de seguridad de repuestos hidráulicos de entrega lenta | paros 15 % más cortos | 60 M | 12 M | 272 M | 593 M | 2,6 meses |
| Inyección: sostener el cumplimiento del preventivo | 8 % menos fallas | 0 M | 96 M | 106 M | 254 M | inmediata |
| Instrumentista en los turnos de tarde y noche | paros 30 % más cortos | 0 M | 190 M | 586 M | 1.407 M | inmediata |

Cifras en millones de COP. El valor de una hora de paro supone que toda hora parada es producción perdida; el simulador permite bajar ese porcentaje.
