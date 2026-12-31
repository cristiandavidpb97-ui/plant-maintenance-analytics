import plotly.graph_objects as go
import streamlit as st
from common import (
    BLUE,
    GRAY,
    GREEN,
    ORANGE,
    by_selection,
    fmt,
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

setup_page("2 · Costos", "💰")
sel = sidebar_filters()
assets, parts = load("dim_asset"), load("dim_part")
km = by_selection(load("kpi_asset_month"), sel, "month_start")
wo = by_selection(load("fct_work_orders"), sel, "date_day")
k = plant_kpis(km)

c = st.columns([1.15, 1.25, 1.5, 0.9, 1.3])
c[0].metric("Costo total (M COP)", millions(k["maintenance_cost"] + k["downtime_cost"]), help="Mantenimiento más producción perdida.")
c[1].metric("Mantenimiento (M COP)", millions(k["maintenance_cost"]), help="Mano de obra, repuestos y servicios externos.")
c[2].metric("Producción perdida (M COP)", millions(k["downtime_cost"]), help="Horas de paro no programado por el costo por hora de cada máquina.")
c[3].metric("Trabajo reactivo", pct(k["reactive_pct"], 0), help="Horas hombre de correctivos y emergencias sobre el total de horas hombre.")
c[4].metric("Por hora operada (COP)", num(k["maintenance_cost"] / k["operating_hours"]), help="Costo de mantenimiento entre horas de operación.")
st.caption(
    "La producción perdida valora cada hora de paro no programado, dentro del tiempo programado, con el costo por hora de la máquina. "
    "Supone que toda hora parada es producción perdida: es un techo, no una cifra contable."
)

tab1, tab2, tab3 = st.tabs(["En qué se va la plata", "Por clase de máquina", "Repuestos críticos"])

with tab1:
    m = km.groupby("month_start")[["parts_cost", "labour_cost", "external_cost"]].sum() / 1e6
    fig = go.Figure()
    for col, name, colour in (("parts_cost", "Repuestos", BLUE), ("labour_cost", "Mano de obra", ORANGE), ("external_cost", "Servicios externos", GREEN)):
        fig.add_bar(x=m.index, y=m[col], name=name, marker_color=colour, marker_line={"color": "white", "width": 1},
                    hovertemplate="%{x|%m/%Y}: %{y:,.0f} M COP<extra>" + name + "</extra>")
    fig.update_layout(barmode="stack", bargap=0.25)
    fig.update_yaxes(title="Millones de COP")
    month_axis(fig, m.index)
    st.plotly_chart(style(fig, 360), width="stretch")
    types = load("dim_order_type")
    by_type = wo[wo.status != "CANCELADA"].merge(types[["order_type", "order_type_name_es", "sort_order"]], on="order_type").groupby(["sort_order", "order_type_name_es"]).agg(
        ordenes=("order_number", "count"), horas=("labour_hours", "sum"), costo=("maintenance_cost", "sum")).reset_index()
    by_type["% del costo"] = 100 * by_type.costo / by_type.costo.sum()
    by_type["Costo por orden (COP)"] = by_type.costo / by_type.ordenes
    st.dataframe(by_type.rename(columns={"order_type_name_es": "Tipo de orden", "ordenes": "Órdenes", "horas": "Horas hombre"}).assign(**{"Costo (M COP)": by_type.costo / 1e6})
                 .set_index("Tipo de orden")[["Órdenes", "Horas hombre", "Costo (M COP)", "% del costo", "Costo por orden (COP)"]]
                 .style.format({"Órdenes": fmt(0), "Horas hombre": fmt(0), "Costo (M COP)": fmt(0), "% del costo": fmt(1), "Costo por orden (COP)": fmt(0)}),
                 width="stretch")

with tab2:
    by_cls = km[km.asset_id != "DESCONOCIDO"].merge(assets[["asset_id", "class_name_es"]], on="asset_id").groupby("class_name_es")[
        ["maintenance_cost", "downtime_cost", "operating_hours", "labour_cost", "parts_cost", "external_cost", "labour_hours", "reactive_labour_hours"]].sum()
    by_cls["por_hora"] = by_cls.maintenance_cost / by_cls.operating_hours
    by_cls = by_cls.sort_values("por_hora")
    left, right = st.columns(2)
    with left:
        st.markdown("**Costo de mantenimiento por hora de operación (COP)**")
        fig = go.Figure(go.Bar(y=by_cls.index, x=by_cls.por_hora, orientation="h", marker_color=BLUE, text=[num(v) for v in by_cls.por_hora], textposition="outside",
                               hovertemplate="%{y}: %{x:,.0f} COP por hora<extra></extra>"))
        fig.update_xaxes(visible=False, range=[0, by_cls.por_hora.max() * 1.2])
        fig.update_layout(bargap=0.4)
        st.plotly_chart(style(fig, 480, legend_top=False), width="stretch")
    with right:
        st.markdown("**Producción perdida por cada peso de mantenimiento**")
        ratio = (by_cls.downtime_cost / by_cls.maintenance_cost).sort_values()
        fig = go.Figure(go.Bar(y=ratio.index, x=ratio.values, orientation="h", marker_color=GRAY, text=[num(v, 1) for v in ratio.values], textposition="outside",
                               hovertemplate="%{y}: %{x:.1f}<extra></extra>"))
        fig.update_xaxes(visible=False, range=[0, ratio.max() * 1.2])
        fig.update_layout(bargap=0.4)
        st.plotly_chart(style(fig, 480, legend_top=False), width="stretch")
    st.caption("Donde la segunda gráfica es alta, una falla cuesta mucho más por lo que se deja de producir que por lo que cuesta repararla: ahí rinde más prevenir.")

with tab3:
    st.markdown(
        "Un repuesto es **crítico** cuando tarda en llegar y aparece en fallas costosas, aunque se gaste poco en él. "
        "La última columna dice cuántas horas de paro cuestan lo mismo que tener una unidad en el estante."
    )
    usage = load("fct_parts_usage")
    fails = wo[wo.is_failure][["order_number", "wait_hours", "unplanned_downtime_hours", "downtime_cost"]]
    u = usage.merge(fails, on="order_number")
    g = u.groupby("part_code").agg(fallas=("order_number", "nunique"), espera=("wait_hours", "mean"), horas=("unplanned_downtime_hours", "sum"), costo_paro=("downtime_cost", "sum"))
    g = g.merge(parts, left_index=True, right_on="part_code")
    min_days = st.slider("Días de entrega del proveedor (mínimo)", 1, 25, 8)
    g = g[g.lead_time_days >= min_days].sort_values("costo_paro", ascending=False).head(15)
    g["Horas de paro que pagan una unidad"] = g.unit_cost_2024 / (g.costo_paro / g.horas)
    st.dataframe(
        g.assign(**{"Costo unitario (M COP)": g.unit_cost_2024 / 1e6, "Costo de esos paros (M COP)": g.costo_paro / 1e6})
        .rename(columns={"part_code": "Código", "part_description": "Repuesto", "lead_time_days": "Días de entrega", "is_imported": "Importado", "fallas": "Fallas", "espera": "Espera media (h)"})
        .set_index("Código")[["Repuesto", "Días de entrega", "Importado", "Costo unitario (M COP)", "Fallas", "Espera media (h)", "Costo de esos paros (M COP)", "Horas de paro que pagan una unidad"]]
        .style.format({"Costo unitario (M COP)": fmt(2), "Espera media (h)": fmt(1), "Costo de esos paros (M COP)": fmt(0), "Horas de paro que pagan una unidad": fmt(1)}),
        width="stretch", height=560)
