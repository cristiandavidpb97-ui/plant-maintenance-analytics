import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from common import BLUE, GRAY, ORANGE, by_selection, fmt, load, month_axis, num, pct, setup_page, sidebar_filters, style
from plotly.subplots import make_subplots

setup_page("3 · Preventivo y trabajo pendiente", "🗓️")
sel = sidebar_filters()
assets = load("dim_asset")
pm = by_selection(load("fct_pm_compliance"), sel, "date_day")
km = by_selection(load("kpi_asset_month"), sel, "month_start")
wo = by_selection(load("fct_work_orders"), sel, "date_day")
plans = load("dim_pm_plan")

done = pm[pm.outcome != "PENDIENTE"]
c = st.columns(4)
c[0].metric("Cumplimiento del preventivo", pct(100 * (done.outcome == "A_TIEMPO").mean()), help="Trabajos hechos dentro de la tolerancia de su plan, sobre los que ya debían estar hechos.")
c[1].metric("Hechos tarde", f"{num((done.outcome == 'TARDE').sum())} · {pct(100 * (done.outcome == 'TARDE').mean())}")
c[2].metric("Omitidos", f"{num((done.outcome == 'OMITIDO').sum())} · {pct(100 * (done.outcome == 'OMITIDO').mean())}", help="Cancelados: nunca se hicieron.")
c[3].metric("Pendientes a la fecha", num((pm.outcome == "PENDIENTE").sum()))

tab1, tab2, tab3 = st.tabs(["Cumplimiento y fallas", "Por plan y por área", "Trabajo pendiente"])

with tab1:
    st.markdown(
        "El cumplimiento del preventivo es un **indicador adelantado**: cuando cae, las fallas suben uno o dos meses después. "
        "Elija **Inyección** en el filtro de área para ver el caso más claro (junio a septiembre de 2025)."
    )
    main = done[done.plan_code.isin(["MENS", "TRIM"])].assign(month_start=lambda d: d.date_day.dt.to_period("M").dt.to_timestamp())
    comp_m = main.groupby("month_start").apply(lambda g: 100 * (g.outcome == "A_TIEMPO").mean(), include_groups=False)
    f = km[km.asset_id != "DESCONOCIDO"].groupby("month_start")[["failures", "operating_hours"]].sum()
    rate = 1000 * f.failures / f.operating_hours
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.09, row_heights=[0.5, 0.5])
    fig.add_scatter(x=comp_m.index, y=comp_m.values, mode="lines", line={"color": BLUE, "width": 3}, name="Cumplimiento del preventivo mensual y trimestral (%)",
                    hovertemplate="%{x|%m/%Y}: %{y:.0f} %<extra></extra>", row=1, col=1)
    fig.add_scatter(x=rate.index, y=rate.values, mode="lines", line={"color": ORANGE, "width": 3}, name="Fallas por cada 1.000 horas de operación",
                    hovertemplate="%{x|%m/%Y}: %{y:.2f}<extra></extra>", row=2, col=1)
    fig.update_yaxes(range=[0, 105], ticksuffix=" %", row=1, col=1)
    fig.update_yaxes(rangemode="tozero", row=2, col=1)
    month_axis(fig, rate.index)
    st.plotly_chart(style(fig, 520), width="stretch")
    both = pd.DataFrame({"cumplimiento": comp_m, "fallas": rate}).dropna()
    if len(both) >= 12:
        lags = {k: both.cumplimiento.shift(k).corr(both.fallas) for k in range(4)}
        st.caption("Correlación entre el cumplimiento y la tasa de fallas del mismo mes y de los meses siguientes: "
                   + " · ".join(f"{k} mes{'es' if k != 1 else ''}: {num(v, 2)}" for k, v in lags.items())
                   + ". Negativa quiere decir que a menor cumplimiento, más fallas.")

with tab2:
    left, right = st.columns(2)
    with left:
        st.markdown("**Por plan**")
        by_plan = done.merge(plans[["plan_code", "plan_name_es", "interval_days", "tolerance_days"]], on="plan_code").groupby(["interval_days", "plan_name_es", "tolerance_days"]).agg(
            trabajos=("order_number", "count"), a_tiempo=("outcome", lambda v: 100 * (v == "A_TIEMPO").mean()), omitidos=("outcome", lambda v: 100 * (v == "OMITIDO").mean()),
            dias_tarde=("days_late", "median")).reset_index()
        st.dataframe(by_plan.rename(columns={"plan_name_es": "Plan", "tolerance_days": "Tolerancia (días)", "trabajos": "Trabajos", "a_tiempo": "% a tiempo", "omitidos": "% omitidos",
                                             "dias_tarde": "Mediana de días después de la fecha"}).set_index("Plan").drop(columns="interval_days")
                     .style.format({"Trabajos": fmt(0), "% a tiempo": fmt(1), "% omitidos": fmt(1), "Mediana de días después de la fecha": fmt(0)}), width="stretch")
    with right:
        st.markdown("**Por área**")
        by_area = done.merge(assets[["asset_id", "area_name_es"]], on="asset_id").groupby("area_name_es").outcome.apply(lambda v: 100 * (v == "A_TIEMPO").mean()).sort_values()
        fig = go.Figure(go.Bar(y=by_area.index, x=by_area.values, orientation="h", marker_color=[ORANGE if v == by_area.min() else BLUE for v in by_area.values],
                               text=[pct(v) for v in by_area.values], textposition="outside", hovertemplate="%{y}: %{x:.1f} %<extra></extra>"))
        fig.update_xaxes(visible=False, range=[0, 118])
        fig.update_layout(bargap=0.4)
        st.plotly_chart(style(fig, 320, legend_top=False), width="stretch")

with tab3:
    st.markdown(
        "Trabajo que ya debería estar hecho al final de cada semana: correctivos creados y sin terminar, y preventivos pasados de su fecha. "
        "Esta vista usa toda la planta (los filtros de año y área no aplican)."
    )
    back = load("kpi_backlog_week")
    fig = go.Figure()
    for group, name, colour in (("REACTIVO", "Correctivo", ORANGE), ("PROACTIVO", "Preventivo vencido", BLUE), ("MEJORA", "Mejoras", GRAY)):
        s = back[back.work_group == group]
        fig.add_scatter(x=s.week_start, y=s.open_orders, mode="lines", name=name, line={"color": colour, "width": 2.5},
                        hovertemplate="%{x|%d/%m/%Y}: %{y} órdenes<extra>" + name + "</extra>")
    fig.update_yaxes(title="Órdenes pendientes")
    month_axis(fig, back.week_start.dt.to_period("M").dt.to_timestamp())
    st.plotly_chart(style(fig, 360), width="stretch")
    all_wo = load("fct_work_orders")
    open_o = all_wo[all_wo.status.isin(["ABIERTA", "EN_ESPERA_REPUESTO"])].copy()
    as_of = all_wo.created_at.max()
    open_o["edad"] = (as_of - open_o.scheduled_date.fillna(open_o.created_at)).dt.days
    open_o["rango"] = pd.cut(open_o.edad, [-1, 7, 30, 90, 10_000], labels=["Hasta 7 días", "8 a 30 días", "31 a 90 días", "Más de 90 días"])
    types = load("dim_order_type")
    aging = open_o.merge(types[["order_type", "order_type_name_es", "sort_order"]], on="order_type").pivot_table(index=["sort_order", "order_type_name_es"], columns="rango",
                                                                                                             values="order_number", aggfunc="count", fill_value=0, observed=False)
    aging.index = aging.index.droplevel(0)
    aging.index.name = "Tipo de orden"
    st.markdown("**Antigüedad de las órdenes abiertas a la fecha del reporte**")
    st.dataframe(aging, width="stretch")
    st.caption("Los correctivos abiertos hace más de 90 días casi nunca son trabajo real: suelen estar hechos y sin cerrar en el sistema. Inflan el pendiente y esconden lo que sí hay que atender.")
