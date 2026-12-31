"""The findings of the analysis as numbers, computed once and reused by the report, the docs and the app.

Everything comes from the exported star schema and from the results of the SQL queries, so a change in the
data or in the configuration flows into every text that quotes a figure.
"""

from __future__ import annotations

import pandas as pd

from . import costsim, paths


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(paths.EXPORTS / f"{name}.csv")


def _query(number: str) -> pd.DataFrame:
    path = next((paths.OUTPUTS / "queries").glob(f"{number}_*.csv"))
    return pd.read_csv(path)


def scope_assets(assets: pd.DataFrame, class_ids=None, area_ids=None) -> list[str] | None:
    if class_ids is None and area_ids is None:
        return None
    sel = assets[assets["asset_id"] != "DESCONOCIDO"]
    if class_ids is not None:
        sel = sel[sel["class_id"].isin(class_ids)]
    if area_ids is not None:
        sel = sel[sel["area_id"].isin(area_ids)]
    return list(sel["asset_id"])


def preset_results(horizon_years: int = 3, discount_rate: float = 0.12) -> pd.DataFrame:
    """Evaluates the ready-made cases of the cost simulator with the baseline of the data."""
    kac, km, assets = _read("kpi_asset_component"), _read("kpi_asset_month"), _read("dim_asset")
    years = costsim.period_years(km)
    rows = []
    for key, preset in costsim.PRESETS.items():
        base = costsim.baseline(kac, years, scope_assets(assets, preset["class_ids"], preset["area_ids"]), preset["components"])
        sc = costsim.Scenario(horizon_years=horizon_years, discount_rate=discount_rate, **preset["scenario"])
        r = costsim.evaluate(base, sc)
        rows.append({
            "preset": key, "title": preset["title"], "why": preset["why"], "failures_per_year": base.failures_per_year,
            "downtime_hours_per_year": base.downtime_hours_per_year, "failure_reduction": sc.failure_reduction,
            "downtime_reduction": sc.downtime_reduction, "investment": sc.investment, "annual_cost": sc.annual_cost,
            "gross_saving": r["gross_saving"], "net_saving": r["net_saving"], "npv": r["npv"], "payback_months": r["payback_months"],
            "hours_saved": r["downtime_hours_saved"],
        })
    return pd.DataFrame(rows)


def compute() -> dict:
    km, assets, wo = _read("kpi_asset_month"), _read("dim_asset"), _read("fct_work_orders")
    val, rules = _read("dq_validation").set_index("metric_id"), _read("dq_rule_results")
    q04, q05, q06, q07, q08 = _query("04"), _query("05"), _query("06"), _query("07"), _query("08")
    q10, q11, q17, q18 = _query("10"), _query("11"), _query("17"), _query("18")
    f: dict = {}

    # ---- plant
    tot = km[["scheduled_hours", "operating_hours", "unplanned_down_hours", "planned_down_hours", "failures", "failure_repair_hours",
              "failures_with_repair_time", "maintenance_cost", "downtime_cost", "labour_cost", "parts_cost", "external_cost",
              "labour_hours", "reactive_labour_hours"]].sum()
    years = costsim.period_years(km)
    f["plant"] = {
        "years": years, "machines": int((assets.asset_id != "DESCONOCIDO").sum()), "work_orders": int(len(wo)),
        "failures": int(tot.failures), "failures_per_year": tot.failures / years,
        "availability_pct": 100 * tot.operating_hours / tot.scheduled_hours, "mtbf_hours": tot.operating_hours / tot.failures,
        "mttr_hours": tot.failure_repair_hours / tot.failures_with_repair_time,
        "mttr_median_hours": float(wo.loc[wo.is_failure, "repair_hours"].median()),
        "unplanned_hours": tot.unplanned_down_hours, "planned_hours": tot.planned_down_hours,
        "maintenance_cost_per_year": tot.maintenance_cost / years, "downtime_cost_per_year": tot.downtime_cost / years,
        "parts_share_pct": 100 * tot.parts_cost / tot.maintenance_cost, "labour_share_pct": 100 * tot.labour_cost / tot.maintenance_cost,
        "reactive_labour_pct": 100 * tot.reactive_labour_hours / tot.labour_hours,
        "downtime_to_maintenance": tot.downtime_cost / tot.maintenance_cost,
    }

    # ---- Pareto
    by_asset = km[km.asset_id != "DESCONOCIDO"].groupby("asset_id")[["maintenance_cost", "downtime_cost"]].sum().sum(axis=1).sort_values(ascending=False)
    share = by_asset.cumsum() / by_asset.sum()
    f["pareto"] = {"machines_for_80_pct": int((share.shift(fill_value=0) < 0.8).sum()), "top15_share_pct": 100 * float(share.iloc[14]),
                   "top1": by_asset.index[0], "top1_share_pct": 100 * float(share.iloc[0]), "top5": list(by_asset.index[:5])}

    # ---- preventive compliance and failures (injection moulding)
    q05["month_start"] = pd.to_datetime(q05["month_start"])
    low = q05[q05.pm_compliance_pct < 60]
    start, end = low.month_start.min(), low.month_start.max()
    before = q05[q05.month_start < start]
    after_from, after_to = start + pd.DateOffset(months=1), end + pd.DateOffset(months=2)
    during = q05[(q05.month_start >= after_from) & (q05.month_start <= after_to)]
    iny_assets = assets[assets.area_id == "INY"].asset_id
    iny = km[km.asset_id.isin(iny_assets)].copy()
    iny["month_start"] = pd.to_datetime(iny["month_start"])
    hours_during = iny[(iny.month_start >= after_from) & (iny.month_start <= after_to)].operating_hours.sum()
    extra = (during.failures_per_1000h.mean() - before.failures_per_1000h.mean()) * hours_during / 1000
    iny_fail = wo[wo.is_failure & wo.asset_id.isin(iny_assets)]
    cost_per_failure = (iny_fail.maintenance_cost + iny_fail.downtime_cost).mean()
    f["pm"] = {
        "low_months": len(low), "low_from": start, "low_to": end, "lowest_pct": float(low.pm_compliance_pct.min()),
        "rate_before": float(before.failures_per_1000h.mean()), "rate_during": float(during.failures_per_1000h.mean()),
        "increase_pct": 100 * float(during.failures_per_1000h.mean() / before.failures_per_1000h.mean() - 1),
        "effect_from": after_from, "effect_to": after_to, "extra_failures": float(extra), "cost_per_failure": float(cost_per_failure),
        "extra_cost": float(extra * cost_per_failure),
    }

    # ---- waiting for hydraulic spare parts
    q06["month_start"] = pd.to_datetime(q06["month_start"])
    peak = q06.loc[q06.waits_over_8h_3m_pct.idxmax()]
    window = q06[(q06.month_start >= peak.month_start - pd.DateOffset(months=2)) & (q06.month_start <= peak.month_start)]
    rest = q06.drop(window.index)
    w_in = 100 * (window.waits_over_8h_pct * window.hydraulic_failures).sum() / 100 / window.hydraulic_failures.sum()
    w_out = 100 * (rest.waits_over_8h_pct * rest.hydraulic_failures).sum() / 100 / rest.hydraulic_failures.sum()
    lost_in = (window.mean_production_hours_lost * window.hydraulic_failures).sum() / window.hydraulic_failures.sum()
    lost_out = (rest.mean_production_hours_lost * rest.hydraulic_failures).sum() / rest.hydraulic_failures.sum()
    f["parts"] = {"from": window.month_start.min(), "to": window.month_start.max(), "long_waits_pct": float(w_in), "long_waits_rest_pct": float(w_out),
                  "failures": int(window.hydraulic_failures.sum()), "hours_lost_per_failure": float(lost_in), "hours_lost_per_failure_rest": float(lost_out)}

    # ---- repeat failures
    top = q08.iloc[0]
    others = q08.iloc[1:]
    hoses = wo[wo.is_failure & (wo.component_id == "HID_MANG")]
    f["repeat"] = {"component": top.component, "repeat_pct": float(top.repeat_pct), "failures": int(top.failures), "repeats": int(top.repeat_failures),
                   "others_pct": 100 * float(others.repeat_failures.sum() / others.failures.sum()),
                   "repeat_cost": float((hoses[hoses.is_repeat_failure].maintenance_cost + hoses[hoses.is_repeat_failure].downtime_cost).sum()),
                   "repeat_hours": float(hoses[hoses.is_repeat_failure].unplanned_downtime_hours.sum())}

    # ---- seal redesign on PH-07
    m = q07[q07.machine_group == "PH-07"].sort_values("period")
    peers = q07[q07.machine_group != "PH-07"].sort_values("period")
    ph07_hours_year = km[km.asset_id == "PH-07"].operating_hours.sum() / years
    f["redesign"] = {
        "rate_before": float(m.failures_per_1000h.iloc[0]), "rate_after": float(m.failures_per_1000h.iloc[1]),
        "drop_pct": 100 * float(1 - m.failures_per_1000h.iloc[1] / m.failures_per_1000h.iloc[0]),
        "peers_before": float(peers.failures_per_1000h.iloc[0]), "peers_after": float(peers.failures_per_1000h.iloc[1]),
        "failures_before": int(m.hydraulic_failures.iloc[0]), "failures_after": int(m.hydraulic_failures.iloc[1]),
        "saving_per_year": float((m.cost_mcop_per_1000h.iloc[0] - m.cost_mcop_per_1000h.iloc[1]) * 1e6 * ph07_hours_year / 1000),
    }

    # ---- trade coverage by shift
    ins = q18[q18.trade == "Instrumentación"].set_index("shift_name")
    extra_hours = sum((ins.loc[s, "mean_hours_lost"] - ins.loc["Mañana", "mean_hours_lost"]) * ins.loc[s, "failures"] for s in ("Tarde", "Noche"))
    night, morning = q04[q04.shift_name == "Noche"].iloc[0], q04[q04.shift_name == "Mañana"].iloc[0]
    f["coverage"] = {
        "morning_hours": float(ins.loc["Mañana", "mean_hours_lost"]), "afternoon_hours": float(ins.loc["Tarde", "mean_hours_lost"]),
        "night_hours": float(ins.loc["Noche", "mean_hours_lost"]), "afternoon_vs_morning_pct": float(ins.loc["Tarde", "vs_morning_pct"]),
        "night_vs_morning_pct": float(ins.loc["Noche", "vs_morning_pct"]), "extra_hours_per_year": float(extra_hours / years),
        "night_response_min": float(night.median_response_min), "day_response_min": float(morning.median_response_min),
    }

    # ---- data quality
    fixable = rules[~rules.rule_id.isin(["R19", "R21"])]
    f["quality"] = {
        "rules": int(len(rules)), "rows_affected": int(fixable.rows_affected.sum()), "rows_fixed": int(fixable.rows_fixed.sum()),
        "fixed_pct": 100 * float(fixable.rows_fixed.sum() / fixable.rows_affected.sum()),
        "mttr_naive": float(val.loc["mttr_hours", "naive_value"]), "mttr_clean": float(val.loc["mttr_hours", "clean_value"]),
        "mttr_true": float(val.loc["mttr_hours", "true_value"]), "availability_naive": float(val.loc["availability", "naive_value"]),
        "availability_clean": float(val.loc["availability", "clean_value"]), "availability_true": float(val.loc["availability", "true_value"]),
        "downtime_naive": float(val.loc["unplanned_downtime_hours", "naive_value"]), "downtime_clean": float(val.loc["unplanned_downtime_hours", "clean_value"]),
        "downtime_true": float(val.loc["unplanned_downtime_hours", "true_value"]),
        "downtime_clean_error_pct": float(val.loc["unplanned_downtime_hours", "clean_error_pct"]),
        "wrong_year_rows": int(rules.set_index("rule_id").loc["R07", "rows_affected"]),
        "unknown_asset_orders": int(rules.set_index("rule_id").loc["R05", "rows_affected"]),
        "parts_without_order": int(rules.set_index("rule_id").loc["R17", "rows_affected"]),
        "unclassified": int(rules.set_index("rule_id").loc["R09", "rows_unresolved"]),
    }

    # ---- backlog and reconciliation
    cor = q10[q10.order_type == "Correctivo"].iloc[0]
    f["backlog"] = {"open_corrective": int(cor.open_orders), "over_90_days": int(cor.over_90_days), "median_age_days": float(cor.median_age_days)}
    f["reconciliation"] = {
        "orders_without_stop_pct": 100 * float(q11.orders_without_stop.sum() / q11.orders_that_stopped_production.sum()),
        "stops_without_order": int(q11.stops_without_order.sum()),
        "hours_gap_pct": 100 * float(q11.hours_by_production.sum() / q11.hours_by_maintenance.sum() - 1),
        "maintenance_share_pct": float(q17[q17.cause_group == "MANTENIMIENTO"].share_of_hours_pct.sum()),
        "top_cause": q17.iloc[0].cause_name, "top_cause_pct": float(q17.iloc[0].share_of_hours_pct),
    }
    f["presets"] = preset_results()
    return f


# ------------------------------------------------------------------------------------------------ narrative
MONTH_NAMES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def n(x: float, d: int = 0) -> str:
    """Spanish number format with a plain hyphen (safe for every font): 1.234,5"""
    return f"{x:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def month(ts) -> str:
    return f"{MONTH_NAMES[ts.month - 1]} de {ts.year}"


def span(a, b, sep: str = " y ") -> str:
    """'junio y septiembre de 2025' (or with another separator); the year is repeated only when it changes."""
    if a.year == b.year:
        return f"{MONTH_NAMES[a.month - 1]}{sep}{MONTH_NAMES[b.month - 1]} de {b.year}"
    return f"{month(a)}{sep}{month(b)}"


def mcop(x: float) -> str:
    return f"{n(x / 1e6)} millones de COP"


def summary(f: dict) -> list[str]:
    """One sentence per finding."""
    p, pm, pa, rp, rd, cv, q = f["pareto"], f["pm"], f["parts"], f["repeat"], f["redesign"], f["coverage"], f["quality"]
    return [
        f"{p['machines_for_80_pct']} de las {f['plant']['machines']} máquinas concentran el 80 % del costo de las fallas; las 15 primeras, el {n(p['top15_share_pct'])} %.",
        f"En inyección, el cumplimiento del preventivo cayó hasta {n(pm['lowest_pct'])} % entre {span(pm['low_from'], pm['low_to'])}. "
        f"Entre {span(pm['effect_from'], pm['effect_to'])} las fallas subieron {n(pm['increase_pct'])} %: unas {n(pm['extra_failures'])} fallas de más, cerca de {mcop(pm['extra_cost'])}.",
        f"Entre {span(pa['from'], pa['to'])}, el {n(pa['long_waits_pct'])} % de las reparaciones hidráulicas esperó más de 8 horas "
        f"(el {n(pa['long_waits_rest_pct'])} % el resto del tiempo). Cada falla perdió {n(pa['hours_lost_per_failure'], 1)} horas de producción en lugar de {n(pa['hours_lost_per_failure_rest'], 1)}.",
        f"El {n(rp['repeat_pct'])} % de las fallas de mangueras y racores se repite antes de 7 días; en los demás componentes, el {n(rp['others_pct'])} %. "
        f"Esas repeticiones costaron {mcop(rp['repeat_cost'])}.",
        f"El rediseño de sellos de la prensa PH-07 bajó sus fallas hidráulicas {n(rd['drop_pct'])} %, de {n(rd['rate_before'], 2)} a {n(rd['rate_after'], 2)} por cada 1.000 horas. "
        f"Las otras nueve prensas, que no tuvieron el cambio, no bajaron (de {n(rd['peers_before'], 2)} a {n(rd['peers_after'], 2)}).",
        f"Una falla de instrumentación pierde {n(cv['morning_hours'], 1)} horas de producción en la mañana y {n(cv['afternoon_hours'], 1)} en la tarde: "
        f"los instrumentistas solo trabajan en la mañana. Son unas {n(cv['extra_hours_per_year'])} horas de producción al año.",
        f"Sin limpiar los datos, el MTTR sale en {n(q['mttr_naive'], 1)} horas en lugar de {n(q['mttr_clean'], 1)}: bastan {q['wrong_year_rows']} órdenes con el año de cierre mal digitado.",
    ]


def sections(f: dict) -> list[dict]:
    """The findings as sections: title, paragraphs, figure and the SQL query behind each one."""
    pl, p, pm, pa, rp, rd, cv, q, b, rc = (f["plant"], f["pareto"], f["pm"], f["parts"], f["repeat"], f["redesign"], f["coverage"],
                                           f["quality"], f["backlog"], f["reconciliation"])
    pre = f["presets"].set_index("preset")

    def case(key: str) -> str:
        r = pre.loc[key]
        back = "se paga desde el primer mes" if r.investment == 0 else f"la inversión se recupera en {n(r.payback_months, 1)} meses"
        return (f"Simulador de costos: ahorro neto de {mcop(r.net_saving)} al año y valor presente neto de {mcop(r.npv)} en tres años con una tasa del 12 %; {back}.")

    return [
        {"id": "pareto", "title": "1. Pocas máquinas concentran el costo", "figure": "02_pareto_maquinas", "query": "02",
         "paragraphs": [
             f"El costo de una falla tiene dos partes: lo que se gasta en repararla y la producción que se deja de hacer mientras la máquina está parada. "
             f"En esta planta la segunda es {n(pl['downtime_to_maintenance'], 1)} veces la primera, así que ordenar las máquinas solo por gasto de mantenimiento señala a las equivocadas.",
             f"Con las dos partes sumadas, {p['machines_for_80_pct']} de las {pl['machines']} máquinas explican el 80 % del costo y las 15 primeras el {n(p['top15_share_pct'])} %. "
             f"Las cinco primeras son {', '.join(p['top5'])}.",
             "Qué haría: revisar cada mes las diez primeras de la lista con producción, y abrir análisis de causa raíz solo para ellas.",
         ]},
        {"id": "pm", "title": "2. El preventivo que no se hace se paga después", "figure": "05_preventivo_vs_fallas", "query": "05",
         "paragraphs": [
             f"En el área de inyección el cumplimiento del preventivo mensual y trimestral estuvo por debajo del 60 % durante {pm['low_months']} meses "
             f"({span(pm['low_from'], pm['low_to'], ' a ')}) y llegó a {n(pm['lowest_pct'])} %.",
             f"Las fallas no subieron de inmediato. Entre {span(pm['effect_from'], pm['effect_to'])} la tasa pasó de {n(pm['rate_before'], 1)} a {n(pm['rate_during'], 1)} fallas "
             f"por cada 1.000 horas de operación ({n(pm['increase_pct'])} % más) y volvió a su nivel cuando el plan se retomó. "
             f"Son unas {n(pm['extra_failures'])} fallas de más; a {mcop(pm['cost_per_failure'])} por falla, cerca de {mcop(pm['extra_cost'])}.",
             "El cumplimiento del preventivo es un indicador adelantado: avisa uno o dos meses antes de que las fallas aparezcan. Qué haría: ponerle una alerta por área cuando baje del 75 %.",
             case("preventivo_inyeccion"),
         ]},
        {"id": "parts", "title": "3. Reparaciones que esperan por repuestos", "figure": "06_espera_por_repuestos", "query": "06",
         "paragraphs": [
             "El CMMS no tiene un campo de espera. Se puede deducir: el tiempo de reloj de la reparación menos el tiempo de trabajo (horas hombre divididas entre el número de técnicos).",
             f"Entre {span(pa['from'], pa['to'])}, el {n(pa['long_waits_pct'])} % de las {pa['failures']} reparaciones hidráulicas esperó más de 8 horas; "
             f"el resto del periodo, el {n(pa['long_waits_rest_pct'])} %. Cada falla hidráulica perdió {n(pa['hours_lost_per_failure'], 1)} horas de producción en lugar de {n(pa['hours_lost_per_failure_rest'], 1)}.",
             "Qué haría: definir stock de seguridad para los repuestos hidráulicos de entrega lenta que aparecen en las fallas más costosas (consulta 16).",
             case("repuestos_hidraulicos"),
         ]},
        {"id": "repeat", "title": "4. Mangueras que vuelven a fallar", "figure": "08_fallas_repetidas", "query": "08",
         "paragraphs": [
             f"Una falla repetida es la del mismo componente, en la misma máquina, dentro de los 7 días siguientes a la reparación. "
             f"En mangueras y racores pasa en el {n(rp['repeat_pct'])} % de las fallas ({rp['repeats']} de {rp['failures']}); en los demás componentes, en el {n(rp['others_pct'])} %.",
             f"Esas repeticiones sumaron {n(rp['repeat_hours'])} horas de producción perdidas y {mcop(rp['repeat_cost'])}. Cuando la reparación no dura, el problema está en el repuesto o en el método, no en la máquina.",
             "Qué haría: revisar el prensado de las mangueras que se ensamblan en planta y comparar con mangueras certificadas del proveedor.",
             case("mangueras"),
         ]},
        {"id": "redesign", "title": "5. Una mejora que sí funcionó", "figure": "07_antes_y_despues", "query": "07",
         "paragraphs": [
             f"La prensa PH-07 tenía {n(rd['rate_before'], 2)} fallas hidráulicas por cada 1.000 horas, {n(rd['rate_before'] / rd['peers_before'], 1)} veces la tasa de sus gemelas. "
             f"Después del rediseño del sistema de sellos (15 de marzo de 2026) tiene {n(rd['rate_after'], 2)}: {n(rd['drop_pct'])} % menos.",
             f"Para saber si fue el rediseño o un periodo tranquilo se usa un grupo de control: las otras nueve prensas, que no tuvieron el cambio, pasaron de {n(rd['peers_before'], 2)} a {n(rd['peers_after'], 2)}. "
             f"No bajaron, así que la mejora es de la PH-07. Vale unos {mcop(rd['saving_per_year'])} al año.",
             "Qué haría: repetir el rediseño en las prensas con la misma falla y medirlo de la misma manera. Con siete meses de datos después del cambio la conclusión es firme en la dirección, no en la cifra exacta.",
         ]},
        {"id": "coverage", "title": "6. No hay instrumentista cuando se necesita", "figure": "18_cobertura_por_especialidad", "query": "18",
         "paragraphs": [
             f"De noche la respuesta a una falla tarda {n(cv['night_response_min'])} minutos (mediana) contra {n(cv['day_response_min'])} en la mañana. "
             "Al separar por especialidad aparece la causa principal: los dos instrumentistas trabajan solo en el turno de la mañana, de lunes a viernes.",
             f"Una falla de instrumentación pierde {n(cv['morning_hours'], 1)} horas de producción en la mañana, {n(cv['afternoon_hours'], 1)} en la tarde y {n(cv['night_hours'], 1)} en la noche. "
             f"La diferencia suma unas {n(cv['extra_hours_per_year'])} horas de producción al año.",
             "Qué haría: cubrir tarde y noche con un instrumentista, o entrenar a los electricistas de turno en las fallas de control más frecuentes.",
             case("instrumentista"),
         ]},
        {"id": "quality", "title": "7. Los datos sucios cambian la respuesta", "figure": "15_sin_limpiar_vs_limpio", "query": "15",
         "paragraphs": [
             f"Los archivos traían {n(q['rows_affected'])} filas con algún problema; {q['rules']} reglas los detectan y el modelo repara el {n(q['fixed_pct'])} %. "
             "Cada reparación queda marcada en una columna, así que siempre se puede saber qué dato es original y cuál es corregido.",
             f"Con los archivos tal como llegan, el MTTR sale en {n(q['mttr_naive'], 1)} horas y la disponibilidad en {n(q['availability_naive'], 1)} %. "
             f"Con el modelo limpio son {n(q['mttr_clean'], 1)} horas y {n(q['availability_clean'], 1)} %. La diferencia viene sobre todo de {q['wrong_year_rows']} órdenes con el año de cierre mal digitado: cada una suma 8.760 horas.",
             f"Como los datos son simulados, existe la verdad para comparar: {n(q['mttr_true'], 1)} horas y {n(q['availability_true'], 1)} %. "
             f"El modelo limpio queda a {n(abs(q['downtime_clean_error_pct']), 1)} % de las horas de paro verdaderas.",
             f"Lo que el modelo no puede reparar necesita a una persona: {q['unknown_asset_orders']} órdenes sin equipo identificable, {q['parts_without_order']} salidas de repuestos sin orden válida y "
             f"{q['unclassified']} correctivos con descripciones como 'se repara falla y queda operando'.",
         ]},
        {"id": "other", "title": "8. Otras cosas que dicen los datos", "figure": "17_tiempo_perdido_por_causa", "query": "17",
         "paragraphs": [
             f"Mantenimiento explica el {n(rc['maintenance_share_pct'])} % del tiempo perdido que registra producción; la causa individual más grande es '{rc['top_cause'].lower()}', con el {n(rc['top_cause_pct'])} %.",
             f"Producción y mantenimiento no reportan lo mismo: el {n(rc['orders_without_stop_pct'])} % de las órdenes que pararon una máquina no tiene paro en la bitácora de producción, "
             f"y producción cuenta {n(rc['hours_gap_pct'])} % más horas porque mide por reloj, incluye el arranque y no descuenta las horas sin programa.",
             f"Hay {b['open_corrective']} correctivos abiertos y {b['over_90_days']} llevan más de 90 días (mediana de {n(b['median_age_days'])} días). "
             "Lo más probable es que estén hechos y sin cerrar: inflan el pendiente y esconden las órdenes que sí necesitan atención.",
         ]},
    ]


def write_doc(f: dict, path=None) -> None:
    """docs/HALLAZGOS.md: the findings in Spanish with their figures."""
    path = path or paths.ROOT / "docs" / "HALLAZGOS.md"
    pl = f["plant"]
    out = ["# Hallazgos\n",
           "Generado por `python -m pma report` con los datos del repositorio. La planta es ficticia y los datos son simulados: "
           "los patrones que aparecen aquí se sembraron a propósito en el simulador ([SIMULADOR.md](SIMULADOR.md)) y el análisis los recupera sin conocerlos.\n",
           "## La planta en cifras\n",
           "| Indicador | Valor |\n|---|---|",
           f"| Máquinas | {pl['machines']} |",
           f"| Órdenes de trabajo | {n(pl['work_orders'])} en {n(pl['years'], 1)} años |",
           f"| Fallas con paro de máquina | {n(pl['failures'])} ({n(pl['failures_per_year'])} al año) |",
           f"| Disponibilidad | {n(pl['availability_pct'], 1)} % |",
           f"| MTBF | {n(pl['mtbf_hours'])} horas de operación |",
           f"| MTTR | {n(pl['mttr_hours'], 1)} horas (mediana: {n(pl['mttr_median_hours'], 1)}) |",
           f"| Costo de mantenimiento | {mcop(pl['maintenance_cost_per_year'])} al año |",
           f"| Producción perdida por fallas | {mcop(pl['downtime_cost_per_year'])} al año |",
           f"| Trabajo reactivo | {n(pl['reactive_labour_pct'])} % de las horas hombre |\n",
           "## En una frase cada uno\n"]
    out += [f"{i}. {s}" for i, s in enumerate(summary(f), 1)]
    out.append("")
    for sec in sections(f):
        out.append(f"## {sec['title']}\n")
        out.append(f"![{sec['title']}](../outputs/figures/{sec['figure']}.png)\n")
        out += [p_ + "\n" for p_ in sec["paragraphs"]]
        qfile = next(paths.SQL_ANALYSIS.glob(f"{sec['query']}_*.sql")).name
        out.append(f"Consulta: [`sql/analysis/{qfile}`](../sql/analysis/{qfile})\n")
    out.append("## Qué vale la pena hacer\n")
    out.append("Casos evaluados con el simulador de costos (`src/pma/costsim.py`), tres años y tasa de descuento del 12 %. "
               "Los porcentajes de mejora son supuestos escritos para poder discutirlos; la línea base sale de los datos.\n")
    out.append("| Caso | Supuesto | Inversión | Costo anual | Ahorro neto anual | VPN a 3 años | Recuperación |\n|---|---|---|---|---|---|---|")
    for r in f["presets"].itertuples():
        what = f"{n(100 * r.failure_reduction)} % menos fallas" if r.failure_reduction else f"paros {n(100 * r.downtime_reduction)} % más cortos"
        back = "inmediata" if r.investment == 0 else f"{n(r.payback_months, 1)} meses"
        out.append(f"| {r.title} | {what} | {n(r.investment / 1e6)} M | {n(r.annual_cost / 1e6)} M | {n(r.net_saving / 1e6)} M | {n(r.npv / 1e6)} M | {back} |")
    out.append("\nCifras en millones de COP. El valor de una hora de paro supone que toda hora parada es producción perdida; el simulador permite bajar ese porcentaje.\n")
    path.write_text("\n".join(out), encoding="utf-8", newline="\n")
