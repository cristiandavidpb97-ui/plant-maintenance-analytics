import plotly.graph_objects as go
import streamlit as st
from common import BLUE, GRAY, ORANGE, fmt, load, millions, num, setup_page, sidebar_filters, style

from pma import costsim

setup_page("5 · Simulador de costos", "🧮")
sidebar_filters()
assets, comp = load("dim_asset"), load("dim_component")
kac, km = load("kpi_asset_component"), load("kpi_asset_month")
years = costsim.period_years(km)
known = assets[assets.asset_id != "DESCONOCIDO"]
components = comp[~comp.component_id.isin(["SIN_CLASIFICAR", "NO_APLICA"])]

st.markdown(
    """
    **¿Cuánto vale una mejora?** Elija dónde se aplica, cuánto reduce las fallas o la duración de los paros y cuánto cuesta.
    La línea base sale de los datos; los porcentajes de mejora son supuestos suyos.
    """
)

labels = {"": "Caso propio"} | {k: v["title"] for k, v in costsim.PRESETS.items()}
key = st.selectbox("Empezar desde un caso", list(labels), format_func=lambda k: labels[k])
preset = costsim.PRESETS.get(key)
if preset:
    st.info(preset["why"])
base_sc = preset["scenario"] if preset else {"failure_reduction": 0.10, "downtime_reduction": 0.0, "investment": 50_000_000, "annual_cost": 0}

st.subheader("1. Dónde se aplica")
c1, c2, c3 = st.columns(3)
area_names = dict(zip(known.area_id, known.area_name_es, strict=True))
class_names = dict(zip(known.class_id, known.class_name_es, strict=True))
areas = c1.multiselect("Áreas", sorted(area_names), default=(preset or {}).get("area_ids") or [], format_func=lambda a: area_names[a], placeholder="Todas", key=f"a_{key}")
classes = c2.multiselect("Clases de máquina", sorted(class_names), default=(preset or {}).get("class_ids") or [], format_func=lambda a: class_names[a], placeholder="Todas", key=f"c_{key}")
comp_names = dict(zip(components.component_id, components.component_name_es, strict=True))
comps = c3.multiselect("Componentes", list(comp_names), default=(preset or {}).get("components") or [], format_func=lambda a: comp_names[a], placeholder="Todos", key=f"k_{key}")

scope = known
if areas:
    scope = scope[scope.area_id.isin(areas)]
if classes:
    scope = scope[scope.class_id.isin(classes)]
base = costsim.baseline(kac, years, list(scope.asset_id), comps or None)

b = st.columns([0.7, 0.85, 1.0, 1.7, 1.5])
b[0].metric("Máquinas", num(len(scope)))
b[1].metric("Fallas al año", num(base.failures_per_year))
b[2].metric("Horas de paro al año", num(base.downtime_hours_per_year))
b[3].metric("Producción perdida (M COP/año)", millions(base.downtime_cost_per_year))
b[4].metric("Reparaciones (M COP/año)", millions(base.repair_cost_per_year), help="Mano de obra, repuestos y servicios del trabajo correctivo.")
if base.failures_per_year == 0:
    st.warning("No hay fallas en esta selección: amplíe las áreas, las clases o los componentes.")
    st.stop()

st.subheader("2. Qué cambia y cuánto cuesta")
c1, c2, c3 = st.columns(3)
fr = c1.slider("Fallas que se evitan (%)", 0, 100, int(round(100 * base_sc["failure_reduction"])), key=f"fr_{key}") / 100
dr = c2.slider("Paros más cortos (%)", 0, 100, int(round(100 * base_sc["downtime_reduction"])), key=f"dr_{key}") / 100
lost = c3.slider("Parte del paro que es producción realmente perdida (%)", 0, 100, 100, key=f"ls_{key}",
                 help="Si parte de la producción se recupera con inventario o con horas extra, baje este porcentaje.") / 100
c1, c2, c3, c4 = st.columns(4)
investment = c1.number_input("Inversión inicial (millones de COP)", 0.0, 5000.0, base_sc["investment"] / 1e6, 5.0, key=f"inv_{key}") * 1e6
annual = c2.number_input("Costo adicional por año (millones de COP)", 0.0, 2000.0, base_sc["annual_cost"] / 1e6, 5.0, key=f"an_{key}") * 1e6
horizon = c3.slider("Horizonte (años)", 1, 10, 3, key=f"h_{key}")
rate = c4.slider("Tasa de descuento anual (%)", 0, 30, 12, key=f"r_{key}") / 100

sc = costsim.Scenario(failure_reduction=fr, downtime_reduction=dr, lost_share=lost, investment=investment, annual_cost=annual, horizon_years=horizon, discount_rate=rate)
res = costsim.evaluate(base, sc)

st.subheader("3. Resultado")
r = st.columns([1.45, 1.3, 1.0, 0.9, 1.1])
r[0].metric("Ahorro neto (M COP/año)", millions(res["net_saving"]), help=f"{num(res['downtime_hours_saved'])} horas de paro menos al año.")
r[1].metric(f"VPN a {horizon} años (M COP)", millions(res["npv"]), help="Valor presente neto: ahorros descontados menos la inversión.")
r[2].metric("Recuperación", "No se recupera" if res["payback_months"] is None else ("Inmediata" if investment == 0 else f"{num(res['payback_months'], 1)} meses"))
r[3].metric("Fallas al año", num(res["failures_after"]), f"{num(res['failures_after'] - res['failures_before'])}", delta_color="inverse")
be = costsim.break_even_failure_reduction(base, costsim.Scenario(downtime_reduction=dr, lost_share=lost, investment=investment, annual_cost=annual,
                                                                 horizon_years=horizon, discount_rate=rate))
r[4].metric("Punto de equilibrio", "Ni con el 100 %" if be is None else f"{num(100 * be, 1)} %",
            help="Porcentaje de fallas que hay que evitar, como mínimo, para que el valor presente neto no sea negativo.")

left, right = st.columns(2)
with left:
    st.markdown("**De dónde sale el ahorro de un año**")
    fig = go.Figure(go.Waterfall(
        orientation="v", measure=["relative", "relative", "relative", "total"],
        x=["Producción<br>no perdida", "Reparaciones<br>evitadas", "Costo<br>adicional", "Ahorro<br>neto"],
        y=[res["downtime_saving"] / 1e6, res["repair_saving"] / 1e6, -annual / 1e6, 0],
        increasing={"marker": {"color": BLUE}}, decreasing={"marker": {"color": ORANGE}}, totals={"marker": {"color": GRAY}},
        connector={"line": {"color": "#d9dee4"}}, text=[num(v) if abs(v) >= 0.5 else "" for v in (res["downtime_saving"] / 1e6, res["repair_saving"] / 1e6, -annual / 1e6, res["net_saving"] / 1e6)],
        textposition="outside", hovertemplate="%{x}: %{y:,.0f} M COP<extra></extra>"))
    fig.update_yaxes(title="Millones de COP")
    fig.update_xaxes(tickangle=0)
    st.plotly_chart(style(fig, 360, legend_top=False), width="stretch")
with right:
    st.markdown("**Flujo de caja descontado acumulado**")
    flows = costsim.cash_flow_table(res, rate)
    fig = go.Figure(go.Scatter(x=flows.year, y=flows.cumulative_discounted / 1e6, mode="lines+markers", line={"color": BLUE, "width": 3}, marker={"size": 8},
                               hovertemplate="Año %{x}: %{y:,.0f} M COP<extra></extra>"))
    fig.add_hline(y=0, line_color=GRAY, line_dash="dot")
    fig.update_xaxes(title="Año", dtick=1)
    fig.update_yaxes(title="Millones de COP")
    st.plotly_chart(style(fig, 360, legend_top=False), width="stretch")

st.markdown("**Sensibilidad del valor presente neto (millones de COP)**")
grid = costsim.sensitivity(base, sc, [0.0, 0.1, 0.2, 0.3, 0.4, 0.5], [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]) / 1e6
grid.index = [f"{int(100 * v)} % menos fallas" for v in grid.index]
grid.columns = [f"Paros {int(100 * v)} % más cortos" for v in grid.columns]
st.dataframe(grid.style.format(fmt(0)).background_gradient(cmap="RdBu", vmin=-abs(grid.values).max(), vmax=abs(grid.values).max()), width="stretch")
st.caption(
    "El ahorro valora cada hora de paro evitada con el costo por hora de las máquinas elegidas. Es una estimación para comparar opciones, no un presupuesto: "
    "antes de invertir hay que validar en planta el porcentaje de mejora."
)
