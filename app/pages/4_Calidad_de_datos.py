import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from common import BLUE, GRAY, ORANGE, ROOT, fmt, load, num, setup_page, sidebar_filters, style

setup_page("4 · Calidad de datos", "🧹")
sidebar_filters()
rules, val, wo = load("dq_rule_results"), load("dq_validation"), load("fct_work_orders")

info = json.loads((ROOT / "exports" / "powerbi" / "build_info.json").read_text(encoding="utf-8"))
st.markdown(
    f"""
    Los archivos llegan como salen de un sistema de mantenimiento real: tres formatos distintos, órdenes repetidas, fechas invertidas,
    equipos escritos de seis maneras. **{info["rules"]} reglas** en SQL detectan cada problema y lo reparan cuando se puede; cada reparación
    queda marcada en una columna, así que un dato corregido nunca se confunde con uno original.
    """
)
fixable = rules[~rules.rule_id.isin(["R19", "R21"])]
c = st.columns(4)
c[0].metric("Filas con algún problema", num(fixable.rows_affected.sum()))
c[1].metric("Reparadas por el modelo", f"{num(100 * fixable.rows_fixed.sum() / fixable.rows_affected.sum())} %")
c[2].metric("Sin resolver", num(fixable.rows_unresolved.sum()), help="Necesitan a una persona: equipos no identificables, descripciones genéricas, repuestos sin orden.")
c[3].metric("Pruebas automáticas de dbt", num(info["tests"]), help="Corren en cada construcción del modelo; si una falla, el modelo no se publica.")

tab1, tab2, tab3 = st.tabs(["Qué cambió en los indicadores", "Reglas", "Ver las filas reparadas"])

with tab1:
    st.markdown(
        "Los mismos indicadores calculados tres veces: con los archivos **sin limpiar**, con el modelo **limpio** y con la **verdad** del simulador "
        "(lo que realmente pasó en la planta ficticia, que el modelo nunca lee)."
    )
    v = val.set_index("metric_id")
    items = [("mttr_hours", "MTTR (h)", 1, 1), ("unplanned_downtime_hours", "Paro no programado (miles de h)", 1000, 1),
             ("mtbf_hours", "MTBF (h)", 1, 0), ("availability", "Disponibilidad (%)", 1, 1)]
    cols = st.columns(4)
    for col, (key, name, scale, dec) in zip(cols, items, strict=True):
        vals = [v.loc[key, "naive_value"] / scale, v.loc[key, "clean_value"] / scale, v.loc[key, "true_value"] / scale]
        fig = go.Figure(go.Bar(x=["Sin limpiar", "Limpio", "Verdad"], y=vals, marker_color=[ORANGE, BLUE, GRAY], text=[num(x, dec) for x in vals], textposition="outside",
                               hovertemplate="%{x}: %{y:,.2f}<extra></extra>"))
        fig.update_yaxes(visible=False, range=[0, max(vals) * 1.2])
        fig.update_layout(title={"text": name, "font": {"size": 15}}, bargap=0.35)
        col.plotly_chart(style(fig, 300, legend_top=True), width="stretch")
    rows = []
    for r in val.itertuples():
        scale, unit, dec = (1e6, "M COP", 0) if r.metric_id == "maintenance_cost" else (1, r.unit, 1 if r.metric_id in ("mttr_hours", "availability", "pm_compliance") else 0)
        rows.append({"Indicador": r.metric_name, "Unidad": unit, "Sin limpiar": fmt(dec)(r.naive_value / scale), "Limpio": fmt(dec)(r.clean_value / scale),
                     "Verdad": fmt(dec)(r.true_value / scale), "Error sin limpiar (%)": fmt(1, sign=True)(r.naive_error_pct), "Error limpio (%)": fmt(2, sign=True)(r.clean_error_pct)})
    st.dataframe(pd.DataFrame(rows).set_index("Indicador"), width="stretch")
    st.caption("El MTTR sin limpiar se dispara por unas pocas órdenes con el año de cierre mal digitado: cada una suma 8.760 horas a un promedio de pocas horas.")

with tab2:
    d = rules.sort_values("rule_id")
    st.dataframe(
        d.rename(columns={"rule_id": "Regla", "source_name": "Fuente", "rule_name": "Qué detecta", "action_taken": "Qué se hace", "rows_checked": "Revisadas",
                          "rows_affected": "Afectadas", "rows_fixed": "Reparadas", "rows_unresolved": "Sin resolver"}).set_index("Regla")
        [["Fuente", "Qué detecta", "Qué se hace", "Revisadas", "Afectadas", "Reparadas", "Sin resolver"]]
        .style.format({"Revisadas": fmt(0), "Afectadas": fmt(0), "Reparadas": fmt(0), "Sin resolver": fmt(0)}),
        width="stretch", height=780)
    st.caption("R19 y R21 no son errores que el modelo repare: son la lista para conciliar entre producción y mantenimiento.")

with tab3:
    flags = {
        "Fechas de inicio y fin invertidas (R06)": wo.is_dates_swapped,
        "Año equivocado en la fecha de fin (R07)": wo.is_finish_year_fixed,
        "Fecha de fin imputada (R08)": wo.is_finish_imputed,
        "Componente inferido de la descripción (R09)": wo.component_source == "INFERIDO",
        "Correctivo sin clasificar (R09)": wo.component_source == "SIN_CLASIFICAR",
        "Emergencia registrada como preventivo (R11)": wo.is_type_reclassified,
        "Equipo escrito por nombre (R04)": wo.asset_match == "ALIAS",
        "Equipo no identificable (R05)": wo.asset_match == "NO_RESUELTO",
    }
    choice = st.selectbox("Mostrar las órdenes con", list(flags))
    rows = wo[flags[choice]]
    st.markdown(f"**{num(len(rows))} órdenes**. Se muestran las primeras 200 tal como quedan en el modelo limpio.")
    cols = ["order_number", "asset_id", "order_type", "component_id", "status", "reported_at", "started_at", "finished_at", "repair_hours", "finish_source",
            "component_source", "description"]
    st.dataframe(rows[cols].head(200).rename(columns={"order_number": "Orden", "asset_id": "Equipo", "order_type": "Tipo", "component_id": "Componente", "status": "Estado",
                                                       "reported_at": "Reporte", "started_at": "Inicio", "finished_at": "Fin", "repair_hours": "Horas de reparación",
                                                       "finish_source": "Origen de la fecha de fin", "component_source": "Origen del componente", "description": "Descripción"})
                 .set_index("Orden").style.format({"Horas de reparación": fmt(2)}, na_rep="–"), width="stretch", height=520)
