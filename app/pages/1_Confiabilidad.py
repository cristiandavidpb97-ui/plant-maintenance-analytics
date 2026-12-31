import numpy as np
import plotly.graph_objects as go
import streamlit as st
from common import BLUE, GRAY, ORANGE, by_selection, fmt, load, num, setup_page, sidebar_filters, style

setup_page("1 · Confiabilidad", "📉")
sel = sidebar_filters()
assets, comp, shifts = load("dim_asset"), load("dim_component"), load("dim_shift")
km = by_selection(load("kpi_asset_month"), sel, "month_start")
wo = by_selection(load("fct_work_orders"), sel, "date_day")
fail = wo[wo.is_failure].merge(comp[["component_id", "component_name_es", "system_id", "system_name_es", "specialty"]], on="component_id")

tab1, tab2, tab3, tab4 = st.tabs(["Malos actores", "Sistemas y componentes", "Tiempos de reparación", "Fallas repetidas"])

with tab1:
    st.markdown(
        "Un **mal actor** es la máquina que concentra las fallas o el costo. Aquí el costo suma lo que se gasta en reparar y la "
        "producción que se pierde mientras la máquina está parada."
    )
    by_asset = km[km.asset_id != "DESCONOCIDO"].groupby("asset_id")[
        ["failures", "unplanned_down_hours", "operating_hours", "maintenance_cost", "downtime_cost"]].sum()
    by_asset["total_cost"] = by_asset.maintenance_cost + by_asset.downtime_cost
    by_asset = by_asset.sort_values("total_cost", ascending=False)
    by_asset["cum_pct"] = 100 * by_asset.total_cost.cumsum() / by_asset.total_cost.sum()
    top_n = st.slider("Máquinas a mostrar", 5, 30, 15)
    top = by_asset.head(top_n).iloc[::-1]
    left, right = st.columns([1.3, 1])
    with left:
        fig = go.Figure()
        fig.add_bar(y=top.index, x=top.downtime_cost / 1e6, orientation="h", name="Producción perdida", marker_color=BLUE,
                    hovertemplate="%{y}: %{x:,.0f} M COP<extra>Producción perdida</extra>")
        fig.add_bar(y=top.index, x=top.maintenance_cost / 1e6, orientation="h", name="Mantenimiento", marker_color=ORANGE,
                    text=[f"{num(v)} % acum." for v in top.cum_pct], textposition="outside",
                    hovertemplate="%{y}: %{x:,.0f} M COP<extra>Mantenimiento</extra>")
        fig.update_layout(barmode="stack", bargap=0.35)
        fig.update_xaxes(title="Millones de COP", showgrid=True, gridcolor="#eef0f2", range=[0, top.total_cost.max() / 1e6 * 1.18])
        st.plotly_chart(style(fig, max(360, 24 * top_n + 90)), width="stretch")
    with right:
        n80 = int((by_asset.cum_pct.shift(fill_value=0) < 80).sum())
        st.metric("Máquinas que explican el 80 % del costo", f"{n80} de {len(by_asset)}")
        fig = go.Figure(go.Scatter(
            x=by_asset.failures, y=by_asset.unplanned_down_hours, mode="markers", text=by_asset.index,
            marker={"size": 6 + 22 * np.sqrt(by_asset.total_cost / by_asset.total_cost.max()), "color": BLUE, "opacity": 0.65, "line": {"color": "white", "width": 1}},
            hovertemplate="%{text}<br>%{x:.0f} fallas · %{y:.0f} h de paro<extra></extra>"))
        fig.update_xaxes(title="Fallas", showgrid=True, gridcolor="#eef0f2")
        fig.update_yaxes(title="Horas de paro no programado")
        st.plotly_chart(style(fig, 330, legend_top=False), width="stretch")
        st.caption("Cada punto es una máquina; el tamaño es su costo total. Arriba y a la derecha están las que hay que mirar primero.")
    table = by_asset.head(top_n).merge(assets[["asset_id", "asset_name", "criticality"]], left_index=True, right_on="asset_id").set_index("asset_id")
    table.index.name = "Código"
    table["MTBF (h)"] = table.operating_hours / table.failures
    st.dataframe(
        table.assign(**{"Costo total (M COP)": table.total_cost / 1e6})[["asset_name", "criticality", "failures", "unplanned_down_hours", "MTBF (h)", "Costo total (M COP)", "cum_pct"]]
        .rename(columns={"asset_name": "Máquina", "criticality": "Criticidad", "failures": "Fallas", "unplanned_down_hours": "Horas de paro", "cum_pct": "% acumulado"})
        .style.format({"Fallas": fmt(0), "Horas de paro": fmt(0), "MTBF (h)": fmt(0), "Costo total (M COP)": fmt(0), "% acumulado": fmt(1)}),
        width="stretch")

with tab2:
    st.markdown(
        "Para comparar máquinas que trabajan distinto número de horas se usa la **tasa de fallas por cada 1.000 horas de operación**. "
        "La tabla resalta dónde una máquina falla mucho más que el resto de su clase."
    )
    known = fail[fail.system_id.isin(["HID", "MEC", "ELE", "CTL", "NEU", "TER"])]
    left, right = st.columns([1, 1.4])
    with left:
        by_sys = known.groupby("system_name_es").agg(fallas=("order_number", "count"), horas=("unplanned_downtime_hours", "sum")).sort_values("fallas")
        fig = go.Figure(go.Bar(y=by_sys.index, x=by_sys.fallas, orientation="h", marker_color=BLUE, text=[num(v) for v in by_sys.fallas], textposition="outside",
                               hovertemplate="%{y}: %{x:.0f} fallas<extra></extra>"))
        fig.update_xaxes(visible=False, range=[0, by_sys.fallas.max() * 1.18])
        fig.update_layout(bargap=0.4)
        st.plotly_chart(style(fig, 300, legend_top=False), width="stretch")
        by_comp = known.groupby("component_name_es").agg(Fallas=("order_number", "count"), **{"Horas de paro": ("unplanned_downtime_hours", "sum")})
        by_comp["Horas por falla"] = by_comp["Horas de paro"] / by_comp["Fallas"]
        st.dataframe(by_comp.sort_values("Horas de paro", ascending=False).head(12).style.format({"Fallas": fmt(0), "Horas de paro": fmt(0), "Horas por falla": fmt(1)}),
                     width="stretch")
    with right:
        hours = km[km.asset_id != "DESCONOCIDO"].groupby("asset_id").operating_hours.sum()
        grid = known[known.asset_id != "DESCONOCIDO"].groupby(["asset_id", "system_id"]).size().unstack(fill_value=0)
        grid = grid.reindex(hours.index, fill_value=0)
        rate = grid.div(hours, axis=0) * 1000
        cls = assets.set_index("asset_id").class_id.reindex(rate.index)
        peers_fail = grid.groupby(cls).transform("sum") - grid
        peers_hours = (hours.groupby(cls).transform("sum") - hours).replace(0, np.nan)
        ratio = (rate / (peers_fail.div(peers_hours, axis=0) * 1000)).where(grid >= 10)
        out = ratio.stack().rename("veces").dropna().reset_index().sort_values("veces", ascending=False).head(12)
        out["Fallas"] = [grid.loc[a, s] for a, s in zip(out.asset_id, out.system_id, strict=True)]
        out["Tasa por 1.000 h"] = [rate.loc[a, s] for a, s in zip(out.asset_id, out.system_id, strict=True)]
        st.markdown("**Máquina y sistema que más se alejan de sus gemelas**")
        out.index = [f"{a} · {s}" for a, s in zip(out.asset_id, out.system_id, strict=True)]
        out.index.name = "Máquina y sistema"
        if out.empty:
            st.info("No hay combinaciones de máquina y sistema con 10 fallas o más en esta selección.")
        else:
            st.dataframe(out.rename(columns={"veces": "Veces la tasa de su clase"})[["Fallas", "Tasa por 1.000 h", "Veces la tasa de su clase"]]
                         .style.format({"Veces la tasa de su clase": fmt(2), "Tasa por 1.000 h": fmt(2)}).bar(subset=["Veces la tasa de su clase"], color="#f6c3ac"),
                         width="stretch", height=455)
        st.caption("Solo combinaciones con 10 fallas o más. Una máquina sin gemelas en su clase no se puede comparar.")

with tab3:
    st.markdown(
        "El tiempo de reparación es muy asimétrico: la mayoría de los trabajos dura un par de horas y unos pocos duran días. "
        "Por eso la **mediana** describe mejor el trabajo típico que la media."
    )
    closed = fail[fail.status == "CERRADA"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Mediana de reparación", f"{num(closed.repair_hours.median(), 1)} h")
    c2.metric("Media de reparación (MTTR)", f"{num(closed.repair_hours.mean(), 1)} h")
    c3.metric("Percentil 90", f"{num(closed.repair_hours.quantile(0.9), 1)} h")
    c4.metric("Mediana de respuesta", f"{num(60 * closed.response_hours.median())} min")
    left, right = st.columns(2)
    with left:
        bins = [0, 0.5, 1, 2, 4, 8, 16, 32, 64, 1e9]
        labels = ["< 0,5 h", "0,5–1", "1–2", "2–4", "4–8", "8–16", "16–32", "32–64", "> 64 h"]
        hist = closed.repair_hours.groupby(np.digitize(closed.repair_hours, bins) - 1).size().reindex(range(9), fill_value=0)
        fig = go.Figure(go.Bar(x=labels, y=hist.values, marker_color=BLUE, hovertemplate="%{x}: %{y} fallas<extra></extra>"))
        fig.update_yaxes(title="Fallas")
        fig.update_layout(bargap=0.25)
        st.plotly_chart(style(fig, 340, legend_top=False), width="stretch")
        st.caption("Distribución de la duración de la reparación (los intervalos se duplican).")
    with right:
        by = st.radio("Comparar por", ["Turno", "Especialidad", "Sistema"], horizontal=True)
        if by == "Turno":
            g = closed.merge(shifts[["shift_id", "shift_name_es", "sort_order"]], on="shift_id").groupby(["sort_order", "shift_name_es"])
        elif by == "Especialidad":
            g = closed.assign(shift_name_es=closed.specialty.map({"MEC": "Mecánica", "ELE": "Eléctrica", "INS": "Instrumentación"}).fillna("Sin clasificar"),
                              sort_order=0).groupby(["sort_order", "shift_name_es"])
        else:
            g = closed.assign(shift_name_es=closed.system_name_es, sort_order=0).groupby(["sort_order", "shift_name_es"])
        s = g.agg(resp=("response_hours", lambda v: 60 * v.median()), rep=("repair_hours", "median"), lost=("unplanned_downtime_hours", "mean"), n=("order_number", "count")).reset_index()
        fig = go.Figure()
        fig.add_bar(x=s.shift_name_es, y=s.resp, name="Mediana de respuesta (min)", marker_color=GRAY, hovertemplate="%{x}: %{y:.0f} min<extra></extra>")
        fig.add_bar(x=s.shift_name_es, y=60 * s.rep, name="Mediana de reparación (min)", marker_color=BLUE, hovertemplate="%{x}: %{y:.0f} min<extra></extra>")
        fig.update_layout(barmode="group", bargap=0.3)
        fig.update_yaxes(title="Minutos")
        st.plotly_chart(style(fig, 340), width="stretch")
        st.dataframe(s.rename(columns={"shift_name_es": by, "n": "Fallas", "lost": "Horas de producción perdidas por falla"}).set_index(by)[["Fallas", "Horas de producción perdidas por falla"]]
                     .style.format({"Fallas": fmt(0), "Horas de producción perdidas por falla": fmt(2)}), width="stretch")

with tab4:
    st.markdown(
        "Una **falla repetida** es la del mismo componente en la misma máquina dentro de los 7 días siguientes a la reparación. "
        "Cuando una reparación no dura, el problema suele estar en el repuesto o en el método."
    )
    rep = fail[~fail.component_id.isin(["SIN_CLASIFICAR"])].groupby("component_name_es").agg(fallas=("order_number", "count"), repetidas=("is_repeat_failure", "sum"),
                                                                                             horas=("unplanned_downtime_hours", "sum"))
    rep = rep[rep.fallas >= 30]
    rep["pct"] = 100 * rep.repetidas / rep.fallas
    rep = rep.sort_values("pct").tail(12)
    fig = go.Figure(go.Bar(y=rep.index, x=rep.pct, orientation="h", marker_color=[ORANGE if v == rep.pct.max() else BLUE for v in rep.pct],
                           text=[f"{num(p, 1)} %  ({int(r)} de {int(f)})" for p, r, f in zip(rep.pct, rep.repetidas, rep.fallas, strict=True)], textposition="outside",
                           hovertemplate="%{y}: %{x:.1f} %<extra></extra>"))
    fig.update_xaxes(visible=False, range=[0, max(rep.pct.max() * 1.35, 1)])
    fig.update_layout(bargap=0.4)
    st.plotly_chart(style(fig, 430, legend_top=False), width="stretch")
    st.caption("Componentes con 30 fallas o más en la selección.")
