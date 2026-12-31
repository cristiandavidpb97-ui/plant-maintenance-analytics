"""Landing page: plant indicators, trend and navigation."""

import json

import plotly.graph_objects as go
import streamlit as st
from common import (
    BLUE,
    GREEN,
    ROOT,
    by_selection,
    load,
    millions,
    month_axis,
    num,
    pct,
    plant_kpis,
    setup_page,
    sidebar_filters,
    style,
)

setup_page("Mantenimiento de planta · confiabilidad y costos", "🛠️")
sel = sidebar_filters()
km = by_selection(load("kpi_asset_month"), sel, "month_start")
k = plant_kpis(km)

st.markdown(
    """
    De los archivos que exporta un sistema de mantenimiento (órdenes de trabajo duplicadas, fechas invertidas, equipos mal
    escritos) a los indicadores con los que se decide: **MTBF, MTTR, disponibilidad y costo** por máquina y componente.
    Los datos se limpian en **SQL con dbt**, terminan en un **modelo estrella** y alimentan este tablero y uno en Power BI.
    """
)

c = st.columns([1, 0.9, 0.9, 0.9, 1.35, 1.6])
c[0].metric("Disponibilidad", pct(k["availability"]), help="Horas de operación entre horas programadas.")
c[1].metric("MTBF", f"{num(k['mtbf'])} h", help="Horas de operación entre el número de fallas con paro de máquina.")
c[2].metric("MTTR", f"{num(k['mttr'], 1)} h", help="Duración media de la reparación de una falla.")
c[3].metric("Fallas", num(k["failures"]), help="Correctivos de emergencia que pararon la máquina.")
c[4].metric("Mantenimiento (M COP)", millions(k["maintenance_cost"]), help="Mano de obra, repuestos y servicios externos.")
c[5].metric("Producción perdida (M COP)", millions(k["downtime_cost"]), help="Horas de paro no programado por el costo por hora de cada máquina.")

m = km.groupby("month_start")[["operating_hours", "scheduled_hours", "failures"]].sum().sort_index()
roll = m.rolling(3, min_periods=1).sum()
left, right = st.columns(2)
with left:
    st.subheader("MTBF, promedio móvil de 3 meses")
    fig = go.Figure(go.Scatter(x=roll.index, y=roll.operating_hours / roll.failures, mode="lines", line={"color": BLUE, "width": 3},
                               hovertemplate="%{x|%m/%Y}: %{y:.0f} h<extra></extra>"))
    fig.update_yaxes(title="Horas de operación entre fallas")
    month_axis(fig, roll.index)
    st.plotly_chart(style(fig, 320, legend_top=False), width="stretch")
with right:
    st.subheader("Disponibilidad mensual")
    fig = go.Figure(go.Scatter(x=m.index, y=100 * m.operating_hours / m.scheduled_hours, mode="lines", line={"color": GREEN, "width": 3},
                               hovertemplate="%{x|%m/%Y}: %{y:.2f} %<extra></extra>"))
    fig.update_yaxes(title="% del tiempo programado", ticksuffix=" %")
    month_axis(fig, m.index)
    st.plotly_chart(style(fig, 320, legend_top=False), width="stretch")

st.divider()
left, right = st.columns([1.25, 1])
with left:
    st.subheader("Qué dicen los datos")
    try:
        from pma import findings

        for i, sentence in enumerate(findings.summary(findings.compute()), 1):
            st.markdown(f"{i}. {sentence}")
        st.caption("Hallazgos de todo el periodo y toda la planta; no cambian con los filtros. El detalle está en docs/HALLAZGOS.md.")
    except Exception:  # the findings need the query results of the pipeline (outputs/queries)
        st.info("Corra `python scripts/run_pipeline.py` para generar los hallazgos.")
with right:
    st.subheader("Navegación")
    st.page_link("pages/1_Confiabilidad.py", label="1 · Confiabilidad: malos actores, sistemas y tiempos de reparación", icon="📉")
    st.page_link("pages/2_Costos.py", label="2 · Costos: en qué se va la plata y repuestos críticos", icon="💰")
    st.page_link("pages/3_Preventivo.py", label="3 · Preventivo: cumplimiento, fallas y trabajo pendiente", icon="🗓️")
    st.page_link("pages/4_Calidad_de_datos.py", label="4 · Calidad de datos: qué se reparó y qué cambió", icon="🧹")
    st.page_link("pages/5_Simulador.py", label="5 · Simulador: cuánto vale una mejora", icon="🧮")
    info = json.loads((ROOT / "exports" / "powerbi" / "build_info.json").read_text(encoding="utf-8"))
    st.markdown(
        f"""
        **Cómo se construyó**

        1. Un simulador crea una planta ficticia de {len(sel["assets"]) if sel["everything"] else 73} máquinas y sus archivos *sucios* (CMMS, almacén y producción).
        2. Los archivos se cargan sin tocar; {info["models"]} modelos de dbt los limpian con {info["rules"]} reglas y {info["tests"]} pruebas.
        3. El resultado es un modelo estrella: {info["dimensions"]} dimensiones y {info["facts"]} tablas de hechos.
        4. Como la planta es simulada existe la verdad, y el modelo limpio se compara contra ella.
        """
    )
