# Preguntas de entrevista sobre este proyecto (con respuestas modelo)

Formato: pregunta → respuesta modelo. En español primero; al final, las diez más probables en inglés.
Practica en voz alta: una buena respuesta dura entre 45 y 90 segundos. No las memorices palabra por palabra: entiende
la idea y dila con tus palabras. Si no puedes explicar una respuesta, vuelve a la sección de [GUIA_ES.md](GUIA_ES.md).

## A. Negocio y contexto

**1. Cuéntame el proyecto en un minuto.**
> Tomé los archivos que exporta un sistema de mantenimiento, con todos sus errores, y construí el camino completo hasta
> los indicadores con los que se decide: MTBF, MTTR, disponibilidad y costo por máquina. Los datos se limpian con 21
> reglas escritas en SQL y organizadas con dbt, terminan en un modelo estrella y alimentan un informe en Power BI y una
> app. Como los datos son simulados, pude medir contra la verdad: el modelo cuenta las fallas exactas y deja el MTBF a
> menos de 0,1 % del valor real. Sin limpiar, el MTTR se multiplicaba por 8.

**2. ¿Por qué datos simulados y no reales?**
> Por dos razones. Los datos de mantenimiento de una empresa son confidenciales y no van en un portafolio público. Y
> porque un simulador guarda lo que realmente pasó: eso me permitió medir cuánto recupera la limpieza en lugar de
> suponer que funciona. Los errores que metí son los que conozco del trabajo: órdenes repetidas, fechas invertidas,
> equipos escritos de varias maneras, descripciones que no dicen nada.

**3. ¿Quién usaría esto y qué decide con ello?**
> Un jefe de mantenimiento o un ingeniero de confiabilidad. Decide dónde poner el esfuerzo: qué máquinas atacar
> primero, si el preventivo se está cumpliendo, qué repuestos tener en almacén y si una mejora valió la pena.

**4. ¿Cuál fue el hallazgo más importante?**
> Que ordenar las máquinas por lo que se gasta en repararlas señala a las equivocadas. La producción que se pierde
> mientras la máquina está parada es casi cinco veces el costo de la reparación. Con las dos cosas sumadas, 33 de 73
> máquinas explican el 80 % del costo.

**5. ¿Y el hallazgo que más te gustó encontrar?**
> El del preventivo. El cumplimiento en inyección cayó a 13 % durante cuatro meses y las fallas no subieron de
> inmediato: subieron 37 % en los cinco meses siguientes y bajaron cuando se retomó el plan. Muestra que el
> cumplimiento del preventivo es un indicador adelantado.

**6. ¿Qué harías distinto con datos reales?**
> Tres cosas. El diccionario de palabras clave lo armaría leyendo las descripciones que no coinciden, con alguien de
> mantenimiento al lado. Validaría cada regla con casos reales antes de aplicarla, porque una heurística tiene falsos
> positivos. Y como no habría una verdad contra la cual medir, me apoyaría en las pruebas, en la conciliación con
> producción y en revisar los casos raros con la gente de planta.

## B. Calidad y limpieza de datos

**7. ¿Qué problemas tenían los datos?**
> Veintiún tipos. Los más dañinos: órdenes duplicadas, fechas de inicio y fin invertidas, fechas de fin con el año
> equivocado, órdenes cerradas sin fecha de fin, emergencias registradas como preventivo, equipos mal escritos y
> correctivos sin componente. En total, 9.675 filas; el modelo repara el 92 %.

**8. ¿Cómo quitaste los duplicados? ¿Por qué no `select distinct`?**
> Porque las copias no siempre son idénticas: a veces una es una foto vieja de la orden cuando todavía estaba abierta.
> Uso `row_number()` particionando por número de orden y ordenando para que gane la copia cerrada y con fecha de fin.
> Me quedo con la fila número uno.

**9. ¿Cómo detectas una fecha con el año equivocado?**
> Si la reparación parece durar más de 300 días y al restarle un año a la fecha de fin sigue quedando después del
> inicio, es un error de digitación del año. La reparación real más larga dura unos 17 días, así que el umbral no
> atrapa casos legítimos. Fueron solo 60 órdenes, pero cada una sumaba 8.760 horas al promedio.

**10. ¿Qué hiciste con las órdenes cerradas sin fecha de fin?**
> Imputé la fecha con dos fuentes, en orden. Si producción anotó el paro de esa orden, uso el fin del paro menos el
> retraso típico entre el fin de la reparación y el arranque, que calculo como la mediana de los casos donde tengo las
> dos horas. Si no hay paro, uso inicio más horas hombre dividido entre el número de técnicos. Dejo una columna que
> dice de dónde salió cada fecha.

**11. ¿Cómo clasificaste los correctivos sin componente?**
> Con un diccionario de palabras clave sobre la descripción. Normalizo el texto (mayúsculas, sin tildes, sin
> puntuación) y busco las palabras; si coinciden varias gana la más larga. Lo validé de una forma que no necesita la
> verdad: en las órdenes que sí tienen componente, comparé lo que dice el diccionario con lo registrado. Coincide en
> el 95 %.

**12. ¿Cómo sabes que la limpieza no dañó nada?**
> Por tres lados. Las 184 pruebas de dbt: llaves únicas, relaciones, horas que suman, plata que no se pierde al quitar
> duplicados. La comparación con la verdad del simulador. Y cada reparación deja una marca en una columna, así que
> puedo listar exactamente qué filas se tocaron y por qué regla.

**13. ¿Qué no pudiste reparar?**
> Las órdenes sin equipo identificable, las descripciones genéricas y las salidas de repuestos sin orden. No las
> borro: las dejo con un miembro desconocido en la dimensión para que su costo cuente en el total, y las listo para
> que alguien las revise. Eso es más honesto que inventar un valor.

**14. Producción y mantenimiento nunca reportan el mismo tiempo de paro. ¿Lo viste?**
> Sí, y lo medí. Producción reporta 29 % más horas porque mide por reloj, incluye el arranque y no descuenta las horas
> sin programa. Y el 7 % de las órdenes que pararon una máquina no tiene paro anotado en la bitácora. Con las dos
> fuentes emparejadas se puede explicar la diferencia en lugar de discutirla.

## C. SQL

**15. ¿Qué es una función de ventana y dónde la usaste?**
> Calcula sobre un grupo de filas sin colapsarlas, a diferencia de `group by`. Las usé para quitar duplicados
> (`row_number`), para el acumulado del Pareto (`sum() over` con `order by`), para el promedio móvil de tres meses
> (`rows between 2 preceding and current row`) y para traer la falla anterior de cada máquina (`lag`).

**16. Diferencia entre `rank`, `dense_rank` y `row_number`.**
> Con empates, `row_number` numera sin repetir, de forma arbitraria; `rank` repite el número y deja huecos (1, 1, 3);
> `dense_rank` repite y no deja huecos (1, 1, 2). Para quedarme con una sola fila uso `row_number`.

**17. ¿Cómo repartiste un paro entre los turnos?**
> Con un join por traslape de intervalos: el turno empieza antes de que termine el paro y termina después de que
> empieza. De cada traslape tomo el mayor de los inicios y el menor de los finales. Así un paro de 30 horas que cruza
> un domingo solo cuenta las horas de los turnos programados.

**18. ¿Por qué `sum(horas) / sum(fallas)` y no `avg(mtbf)`?**
> Porque el promedio de razones le da el mismo peso a un mes con 5 fallas que a uno con 150. La razón de sumas es el
> indicador verdadero del grupo. En mis datos el promedio de los MTBF mensuales no coincide con el MTBF del periodo.

**19. ¿Qué es un CTE y por qué los usas tanto?**
> Es una consulta con nombre dentro de otra (`with ... as`). Los uso para que cada paso tenga un nombre y se pueda leer
> de arriba abajo. Un CTE por idea: primero las fallas, después la exposición, después la comparación.

**20. ¿Cómo comparaste una máquina con sus gemelas?**
> Calculé la tasa de fallas por cada 1.000 horas de operación, para no castigar a la que trabaja más. Armé la rejilla
> completa de máquina por sistema para que las que tienen cero fallas también cuenten. Y con una ventana sobre la
> clase resté los números de la propia máquina para obtener la tasa del resto.

**21. ¿Cómo supiste que el rediseño funcionó y no fue un periodo tranquilo?**
> Con un grupo de control. Comparé la tasa antes y después en la prensa que tuvo el cambio y en las otras nueve que no
> lo tuvieron. La primera bajó 79 %; las otras no bajaron. Si todo hubiera bajado, no podría atribuirlo al rediseño.

**22. ¿Tu SQL corre en otra base de datos?**
> Corre igual en DuckDB y en PostgreSQL, y lo compruebo con una prueba que ejecuta las 18 consultas en los dos motores
> y exige el mismo resultado. Para lograrlo evité sintaxis propia de un motor, anclé las expresiones regulares y puse
> en una macro el único punto distinto, que es convertir texto en fecha.

## D. Modelado y dbt

**23. ¿Qué es un modelo estrella?**
> Tablas de hechos en el centro, con lo que se mide, y dimensiones alrededor, con los atributos por los que se
> filtra y se agrupa. Es simple de entender, rápido para agregar y es la forma en que Power BI trabaja mejor.

**24. ¿Qué es el grano y cuál es el de tus tablas?**
> Lo que representa una fila. Órdenes: una orden. Turnos: una máquina en un turno programado. Repuestos: una orden y
> un repuesto. Paros: un paro anotado por producción. Preventivo: un trabajo que debía hacerse. Definir el grano es lo
> primero, porque de ahí sale qué se puede sumar.

**25. ¿Por qué dos tablas de hechos para calcular el MTBF?**
> Porque las horas y las fallas tienen granos distintos: las horas existen por turno aunque no haya órdenes, y las
> fallas existen por orden. Comparten las dimensiones de fecha y de máquina, y por eso se pueden dividir.

**26. ¿Qué hace dbt que no haga una carpeta de scripts SQL?**
> Ordena la ejecución por dependencias, porque cada modelo nombra a los que usa con `ref`. Permite declarar pruebas
> al lado de cada columna. Genera la documentación y el grafo. Y con el mismo código cambia de DuckDB a PostgreSQL.

**27. ¿Qué pruebas tienes?**
> De cuatro clases: unicidad y no nulos en las llaves; relaciones entre hechos y dimensiones; valores permitidos; y
> reglas de negocio escritas como consultas, por ejemplo que horas programadas sea igual a paro más operación, o que
> la suma de costos no cambie al quitar duplicados.

**28. ¿Qué es una semilla (seed) y para qué la usaste?**
> Un CSV pequeño que dbt carga como tabla. Las uso para los catálogos y para las equivalencias: todas las formas de
> escribir un tipo de orden, los alias de las máquinas, las palabras clave de cada componente. Son datos que mantiene
> una persona, no código.

**29. ¿Por qué hay una máquina llamada DESCONOCIDO?**
> Para que ninguna orden quede con la llave vacía. Si la borro, su costo desaparece del total de la planta y nadie se
> entera de que hay 73 órdenes sin equipo. Con el miembro desconocido la plata cuenta y el problema queda visible.

**30. ¿Vista o tabla?**
> Staging son vistas: son livianas y siempre reflejan el crudo. Intermediate y marts son tablas porque varios modelos
> las usan y recalcularlas cada vez sería lento, sobre todo en PostgreSQL.

## E. Power BI y DAX

**31. ¿Cómo calculas el MTBF en DAX?**
> `DIVIDE([Horas de operación], [Fallas])`. Las horas son la suma de una tabla de hechos y las fallas un conteo
> filtrado de otra. Como las dos se filtran por las mismas dimensiones, el resultado es correcto en cualquier corte.

**32. ¿Para qué sirve `CALCULATE`?**
> Evalúa una expresión cambiando el contexto de filtro. `Fallas` es
> `CALCULATE(COUNTROWS(fct_work_orders), fct_work_orders[is_failure] = TRUE())`: cuenta órdenes, pero solo las fallas.

**33. ¿Cómo hiciste el promedio móvil?**
> Con `DATESINPERIOD` sobre la tabla de fechas: tomo el último día visible, voy tres meses atrás y recalculo la razón
> en ese periodo. Necesita una tabla de fechas marcada como tal y sin huecos.

**34. ¿Y el porcentaje acumulado del Pareto?**
> Con `ALLSELECTED` armo la tabla de todas las máquinas visibles con su costo, sumo las que cuestan lo mismo o más
> que la actual y divido entre el total. `ALLSELECTED` respeta los segmentadores, `ALL` no. Por eso el visual no lleva
> un filtro Top 10: ese filtro también recorta lo que ve `ALLSELECTED` y el acumulado llegaría a 100 % en la décima.

**35. ¿Cómo sabes que tu informe está bien?**
> Tengo valores esperados que salen del modelo en SQL para cinco combinaciones de filtros. Pongo los segmentadores
> igual y comparo las tarjetas. Si no coincide, casi siempre es una relación mal puesta o un tipo de dato como texto.
> Además, el informe está guardado como proyecto de Power BI (.pbip): el modelo en TMDL y las páginas en PBIR, texto que
> se revisa en git. Una prueba valida esos archivos contra los esquemas de Microsoft y revisa que cada campo exista.

## F. Confiabilidad y estadística

**36. ¿Por qué reportas la mediana del tiempo de reparación además de la media?**
> Porque la distribución es muy asimétrica: la mayoría de las reparaciones dura menos de dos horas y unas pocas duran
> días. La media es 5,4 horas y la mediana 1,6. La media sirve para sumar horas; la mediana describe el trabajo típico.

**37. ¿MTTR y tiempo de paro son lo mismo?**
> No. El MTTR va del inicio al fin de la reparación. El paro empieza antes, cuando se reporta la falla, e incluye la
> espera del técnico. Y el paro que le importa a producción cuenta solo las horas de turnos programados.

**38. ¿Correlación entre preventivo y fallas implica causa?**
> No por sí sola. Lo que me da confianza es el orden en el tiempo (primero cae el cumplimiento, después suben las
> fallas), que pasa en una sola área y que las fallas bajan cuando se retoma el plan. En una planta real buscaría
> además qué otra cosa cambió en esos meses.

**39. ¿Qué es la disponibilidad y qué no incluye?**
> Horas de operación entre horas programadas. Solo descuenta el paro por mantenimiento. No incluye cambios de
> referencia, falta de material ni calidad: para eso está el OEE. En la bitácora de producción, mantenimiento explica
> el 53 % del tiempo perdido.

## G. Herramientas y forma de trabajar

**40. ¿Usaste inteligencia artificial?**
> Sí, y lo digo en el repositorio. La usé para generar gran parte del código, igual que un analista junior se apoya en
> uno senior. Lo que es mío es el conocimiento del oficio, haber revisado y corrido cada pieza y poder explicar cada
> decisión. Si me preguntan por cualquier modelo, lo abro y lo explico.

**41. ¿Cómo te aseguras de que algo generado con IA esté bien?**
> No confiando: comprobando. Por eso el proyecto tiene una verdad contra la cual medir, 184 pruebas de datos, 86 de
> código y la misma consulta corriendo en dos motores. Si algo está mal, una prueba falla.

**42. ¿Qué fue lo más difícil de entender?**
> (Respóndela tú después de estudiar. Buenas candidatas: el join por traslape de intervalos, la razón de sumas entre
> dos tablas de hechos, o `ALLSELECTED` en el Pareto.)

## H. The ten most likely questions, in English

**1. Walk me through the project.**
> I took the raw exports of a maintenance system, with all their errors, and built the path to the numbers a plant
> decides with: MTBF, MTTR, availability and cost per machine. Twenty-one cleaning rules written in SQL and organised
> with dbt feed a star schema, a Power BI report and a small app. Because the data is simulated I could score the
> result against the truth: breakdowns are counted exactly and MTBF is within 0.1 %.

**2. Why simulated data?**
> A company's maintenance data is confidential. And a simulator keeps what really happened, so I could measure how
> much the cleaning recovers instead of assuming it works.

**3. What data quality problems did you find?**
> Duplicated orders, swapped start and finish dates, finish dates with the wrong year, closed orders with no finish
> date, breakdowns filed as preventive work, machines typed in several ways. About 9,700 rows; 92 % repaired.

**4. How did you remove duplicates?**
> With `row_number()` partitioned by order number, ordered so the closed copy with a finish date wins. `select
> distinct` would not work because the copies are not identical: one can be an older snapshot.

**5. What is the grain of your fact tables?**
> One work order; one machine in one scheduled shift; one order and spare part; one production stop; one preventive
> job that was due.

**6. How do you calculate MTBF?**
> Operating hours divided by the number of breakdowns, as a ratio of sums across two fact tables that share the date
> and asset dimensions. Never an average of ratios.

**7. What does dbt give you?**
> Dependency-ordered runs through `ref`, tests declared next to the models, generated documentation, and the same
> code on DuckDB and PostgreSQL.

**8. Tell me about a window function you used.**
> `lag()` over each machine and component to find the previous repair. If the same component fails again within seven
> days I flag it as a repeat failure. Hoses repeat 31 % of the time, other components 5 %.

**9. How do you know the numbers are right?**
> Three ways: 184 dbt data tests, a comparison with the simulator's answer key, and a flag on every repaired row so I
> can list what was changed and by which rule.

**10. What would you do differently with real data?**
> Build the keyword dictionary by reading what does not match, with a maintenance planner next to me; validate each
> rule on real cases; and rely on tests and on reconciliation with production, because there would be no answer key.
