"""Checks the cleaned model against the answer key of the simulator.

A real project has no answer key. This one does because the data is simulated, and that is the point:
it lets us measure how much of the truth the cleaning recovers, instead of assuming it works.
"""

from __future__ import annotations

import pandas as pd

from . import paths, warehouse


def load_truth(truth_dir=paths.DATA_TRUTH) -> dict[str, pd.DataFrame]:
    ts = ["created_at", "reported_at", "failure_at", "started_at", "finished_at"]
    return {
        "orders": pd.read_csv(truth_dir / "work_orders.csv", parse_dates=ts),
        "asset_month": pd.read_csv(truth_dir / "asset_month.csv", parse_dates=["month"]),
        "assets": pd.read_csv(truth_dir / "assets.csv"),
        "parts": pd.read_csv(truth_dir / "parts_usage.csv"),
        "pm": pd.read_csv(truth_dir / "pm_log.csv"),
        "injected": pd.read_csv(truth_dir / "injected_errors.csv"),
    }


def plant_kpis(truth: dict, target: str = "duckdb") -> pd.DataFrame:
    """Naive, cleaned and true value of each plant indicator."""
    impact = warehouse.table("dq_kpi_impact", target=target).set_index("metric_id")
    t_orders, t_month = truth["orders"], truth["asset_month"]
    fail = t_orders[t_orders["order_type"] == "CORRECTIVO_EMERGENCIA"]
    closed = fail[fail["finished_at"].notna()]
    mttr = ((closed["finished_at"] - closed["started_at"]).dt.total_seconds() / 3600).mean()
    cost = t_orders["labour_cost"].sum() + t_orders["external_cost"].sum() + truth["parts"]["line_cost"].sum()
    true = {
        "work_orders": len(t_orders),
        "failures": len(fail),
        "mttr_hours": mttr,
        "unplanned_downtime_hours": t_month["unplanned_down_hours"].sum(),
        "mtbf_hours": t_month["operating_hours"].sum() / len(fail),
        "availability": 100 * t_month["operating_hours"].sum() / t_month["scheduled_hours"].sum(),
        "maintenance_cost": cost,
    }
    out = impact[["sort_order", "metric_name", "unit", "naive_value", "clean_value"]].copy()
    out["true_value"] = pd.Series(true)
    out["naive_error_pct"] = 100 * (out["naive_value"] / out["true_value"] - 1)
    out["clean_error_pct"] = 100 * (out["clean_value"] / out["true_value"] - 1)
    pm_clean = warehouse.query("select outcome, count(*) as n from marts.fct_pm_compliance group by outcome", target).set_index("outcome")["n"]
    pm_true = truth["pm"]["outcome"].value_counts()
    clean_c = 100 * pm_clean.get("A_TIEMPO", 0) / (pm_clean.sum() - pm_clean.get("PENDIENTE", 0))
    true_c = 100 * pm_true.get("ON_TIME", 0) / (pm_true.sum() - pm_true.get("PENDING", 0))
    out.loc["pm_compliance"] = [8, "Cumplimiento del preventivo", "%", float("nan"), clean_c, true_c, float("nan"), 100 * (clean_c / true_c - 1)]
    return out.sort_values("sort_order").reset_index()


def class_kpis(truth: dict, target: str = "duckdb") -> pd.DataFrame:
    """MTBF and availability by machine class: cleaned model against the truth."""
    clean = warehouse.query(
        """select a.class_id, sum(k.failures) as failures, sum(k.operating_hours) as operating_hours,
                  sum(k.scheduled_hours) as scheduled_hours, sum(k.unplanned_down_hours) as unplanned_down_hours
           from marts.kpi_asset_month k join marts.dim_asset a on a.asset_id = k.asset_id
           where k.asset_id <> 'DESCONOCIDO' group by a.class_id""", target).set_index("class_id")
    t = truth["asset_month"].merge(truth["assets"][["asset_id", "class_id"]], on="asset_id")
    true = t.groupby("class_id")[["failures", "operating_hours", "scheduled_hours", "unplanned_down_hours"]].sum()
    out = pd.DataFrame({
        "failures_clean": clean["failures"], "failures_true": true["failures"],
        "mtbf_clean": clean["operating_hours"] / clean["failures"], "mtbf_true": true["operating_hours"] / true["failures"],
        "availability_clean": 100 * clean["operating_hours"] / clean["scheduled_hours"],
        "availability_true": 100 * true["operating_hours"] / true["scheduled_hours"],
        "unplanned_hours_clean": clean["unplanned_down_hours"], "unplanned_hours_true": true["unplanned_down_hours"],
    })
    out["mtbf_error_pct"] = 100 * (out["mtbf_clean"] / out["mtbf_true"] - 1)
    return out.reset_index()


def order_level(truth: dict, target: str = "duckdb") -> pd.DataFrame:
    """How often each repaired attribute equals the truth, order by order."""
    c = warehouse.query(
        """select order_number, asset_id, order_type, is_corrective, component_id, component_source, failure_mode_id,
                  failure_mode_source, technician_id, started_at, finished_at, finish_source
           from intermediate.int_work_orders__cleaned""", target)
    m = c.merge(truth["orders"], on="order_number", suffixes=("", "_true"))
    rows = []

    def add(name, mask, ok):
        n = int(mask.sum())
        rows.append({"check": name, "orders": n, "correct": int((ok & mask).sum()),
                     "accuracy_pct": 100 * float((ok & mask).sum()) / n if n else float("nan")})

    everything = pd.Series(True, index=m.index)
    add("Tipo de orden", everything, m["order_type"] == m["order_type_true"])
    add("Equipo (órdenes con equipo resuelto)", m["asset_id"] != "DESCONOCIDO", m["asset_id"] == m["asset_id_true"])
    assigned = ~m["technician_id"].isin(["SIN_ASIGNAR", "DESCONOCIDO"])
    add("Técnico (órdenes con técnico)", assigned, m["technician_id"] == m["technician_id_true"])
    cor = m["is_corrective"].astype(bool)
    add("Componente: todos los correctivos", cor, m["component_id"] == m["component_id_true"])
    add("Componente: registrado en el CMMS", cor & (m["component_source"] == "REGISTRADO"), m["component_id"] == m["component_id_true"])
    add("Componente: inferido de la descripción", cor & (m["component_source"] == "INFERIDO"), m["component_id"] == m["component_id_true"])
    add("Modo de falla: todos los correctivos", cor, m["failure_mode_id"] == m["failure_mode_id_true"])
    add("Modo de falla: inferido de la descripción", cor & (m["failure_mode_source"] == "INFERIDO"), m["failure_mode_id"] == m["failure_mode_id_true"])
    has_start = m["started_at_true"].notna()
    add("Fecha de inicio (± 1 min)", has_start, (m["started_at"] - m["started_at_true"]).dt.total_seconds().abs() <= 60)
    has_end = m["finished_at_true"].notna()
    add("Fecha de fin (± 1 min)", has_end, (m["finished_at"] - m["finished_at_true"]).dt.total_seconds().abs() <= 60)
    imputed = has_end & m["finish_source"].isin(["IMPUTADO_PARO", "IMPUTADO_HORAS"])
    add("Fecha de fin imputada (± 30 min)", imputed, (m["finished_at"] - m["finished_at_true"]).dt.total_seconds().abs() <= 1800)
    return pd.DataFrame(rows)


def injected_vs_detected(truth: dict, target: str = "duckdb") -> pd.DataFrame:
    """Errors planted by the simulator next to what each rule found."""
    found = warehouse.table("dq_rule_results", target=target).set_index("rule_id")["rows_affected"]
    inj = truth["injected"].groupby(["what", "issue"]).size()

    def n(what, *issues):
        return int(sum(inj.get((what, i), 0) for i in issues))

    pairs = [
        ("R02", "Órdenes duplicadas", n("work_orders", "duplicate_exact", "duplicate_stale")),
        ("R03", "Equipo con otro formato o por nombre (R03 + R04)", n("work_orders", "asset_variant")),
        ("R05", "Equipo no identificable", n("work_orders", "asset_unknown")),
        ("R06", "Fechas invertidas", n("work_orders", "swapped_dates")),
        ("R07", "Año equivocado en la fecha de fin", n("work_orders", "wrong_year_finish")),
        ("R08", "Orden cerrada sin fecha de fin", n("work_orders", "missing_finish_closed")),
        ("R09", "Correctivo sin componente", n("work_orders", "blank_component")),
        ("R11", "Emergencia registrada como preventivo", n("work_orders", "emergency_logged_as_preventive")),
        ("R13", "Horas hombre en otro formato", n("work_orders", "labour_hours_odd_format")),
        ("R14", "Líneas de repuestos duplicadas", n("parts", "duplicate_line")),
        ("R15", "Devoluciones al almacén", n("parts", "return_line")),
        ("R16", "Número de orden mal escrito (reparable)", n("parts", "order_typo_fixable")),
        ("R17", "Salida sin orden o con orden inexistente", n("parts", "without_order", "order_typo_unfixable")),
        ("R18", "Paros duplicados", n("stops", "duplicate")),
    ]
    rows = []
    for rule, name, injected in pairs:
        detected = int(found[rule] + (found["R04"] if rule == "R03" else 0))
        rows.append({"rule_id": rule, "issue": name, "injected": injected, "detected": detected, "difference": detected - injected})
    return pd.DataFrame(rows)


def asset_month_fit(truth: dict, target: str = "duckdb") -> dict:
    """Agreement at the finest reporting grain: machine and month."""
    clean = warehouse.query("select asset_id, month_start, failures, unplanned_down_hours, operating_hours from marts.kpi_asset_month where asset_id <> 'DESCONOCIDO'", target)
    clean["month_start"] = pd.to_datetime(clean["month_start"])
    m = truth["asset_month"].merge(clean, left_on=["asset_id", "month"], right_on=["asset_id", "month_start"], suffixes=("_true", ""))
    return {
        "rows": len(m),
        "failures_exact_pct": 100 * float((m["failures"] == m["failures_true"]).mean()),
        "failures_within_1_pct": 100 * float(((m["failures"] - m["failures_true"]).abs() <= 1).mean()),
        "unplanned_hours_mae": float((m["unplanned_down_hours"] - m["unplanned_down_hours_true"]).abs().mean()),
        "unplanned_hours_corr": float(m["unplanned_down_hours"].corr(m["unplanned_down_hours_true"])),
    }


def run(target: str = "duckdb", out_dir=None) -> dict:
    out_dir = out_dir or paths.OUTPUTS / "validation"
    out_dir.mkdir(parents=True, exist_ok=True)
    truth = load_truth()
    res = {"plant": plant_kpis(truth, target), "classes": class_kpis(truth, target), "orders": order_level(truth, target),
           "injected": injected_vs_detected(truth, target), "asset_month": asset_month_fit(truth, target)}
    # ten significant digits: the last decimals of a float depend on the pandas version, the result does not
    res["plant"].to_csv(out_dir / "plant_kpis_naive_clean_true.csv", index=False, lineterminator="\n", float_format="%.10g")
    res["classes"].to_csv(out_dir / "class_kpis_clean_vs_true.csv", index=False, lineterminator="\n", float_format="%.10g")
    res["orders"].to_csv(out_dir / "order_level_accuracy.csv", index=False, lineterminator="\n", float_format="%.10g")
    res["injected"].to_csv(out_dir / "injected_vs_detected.csv", index=False, lineterminator="\n", float_format="%.10g")
    pd.DataFrame([res["asset_month"]]).to_csv(out_dir / "asset_month_fit.csv", index=False, lineterminator="\n", float_format="%.10g")
    res["plant"].to_csv(paths.EXPORTS / "dq_validation.csv", index=False, lineterminator="\n")        # shown by the app and by Power BI
    return res


# --------------------------------------------------------------------------------------------------- document
def _n(x: float, d: int = 0) -> str:
    if pd.isna(x):
        return ""
    return f"{x:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def write_doc(res: dict, target: str = "duckdb", path=None) -> None:
    """docs/CALIDAD_DE_DATOS.md: the rule catalogue with its counts and the comparison with the truth."""
    path = path or paths.ROOT / "docs" / "CALIDAD_DE_DATOS.md"
    rules = warehouse.table("dq_rule_results", target=target).sort_values("rule_id")
    out = [
        "# Calidad de datos\n",
        "Generado por `python -m pma validate`. Tiene dos partes: qué traían mal los archivos y qué hizo el modelo con cada problema, "
        "y qué tan cerca queda el resultado de la verdad.\n",
        "## 1. Reglas de calidad\n",
        "Cada regla vive en un modelo de dbt (`transform/models`) y deja una marca en la tabla limpia (por ejemplo `is_dates_swapped` o `finish_source`), "
        "así que un dato corregido nunca se confunde con uno original. El conteo lo hace el propio modelo en `marts.dq_rule_results`.\n",
        "| Regla | Fuente | Qué detecta | Qué se hace | Revisadas | Afectadas | Reparadas | Sin resolver |\n|---|---|---|---|---|---|---|---|",
    ]
    for r in rules.itertuples():
        out.append(f"| {r.rule_id} | {r.source_name} | {r.rule_name} | {r.action_taken} | {_n(r.rows_checked)} | {_n(r.rows_affected)} | {_n(r.rows_fixed)} | {_n(r.rows_unresolved)} |")
    out += [
        "\n![Reglas de calidad](../outputs/figures/14_reglas_de_calidad.png)\n",
        "### Lo que queda sin resolver\n",
        "- **R05, equipo no identificable.** La orden dice `N/A`, `VARIOS` o un código que no existe. Se conserva con el equipo `DESCONOCIDO`: su costo cuenta para la planta, no para una máquina.",
        "- **R09 y R10, sin clasificar.** Descripciones como *se repara falla y queda operando* no dicen qué falló. La consulta 12 las lista para devolverlas a los supervisores.",
        "- **R17, repuestos sin orden.** La salida de almacén no tiene orden o tiene una que no existe. El dinero cuenta para la planta, no para una máquina.",
        "- **R19 y R21, producción contra mantenimiento.** No son errores que el modelo repare: son la lista de paros sin orden y de órdenes sin paro para conciliar entre las dos áreas.\n",
        "## 2. Qué habría pasado sin limpiar\n",
        "*Sin limpiar* = los tres archivos apilados y leídos como vienen: copias contadas dos veces, tipos de orden como se registraron, fechas como se digitaron y paros medidos por reloj. "
        "*Verdad* = lo que realmente pasó en la planta simulada (`data/truth`), que el modelo nunca lee.\n",
        "| Indicador | Unidad | Sin limpiar | Limpio | Verdad | Error sin limpiar | Error limpio |\n|---|---|---|---|---|---|---|",
    ]
    for r in res["plant"].itertuples():
        scale, dec = (1e6, 0) if r.metric_id == "maintenance_cost" else (1, 1 if r.metric_id in ("mttr_hours", "mtbf_hours", "availability", "pm_compliance") else 0)
        unit = "M COP" if r.metric_id == "maintenance_cost" else r.unit
        ne = "" if pd.isna(r.naive_error_pct) else f"{_n(r.naive_error_pct, 1)} %"
        out.append(f"| {r.metric_name} | {unit} | {_n(r.naive_value / scale, dec)} | {_n(r.clean_value / scale, dec)} | {_n(r.true_value / scale, dec)} | {ne} | {_n(r.clean_error_pct, 2)} % |")
    out += [
        "\n![Sin limpiar contra limpio](../outputs/figures/15_sin_limpiar_vs_limpio.png)\n",
        "El paro no programado limpio queda un poco por debajo de la verdad por dos razones que no son errores del modelo: el CMMS registra la hora del reporte, "
        "que llega unos minutos después de la falla, y las órdenes sin equipo identificable no se pueden asignar a ninguna máquina.\n",
        "## 3. Orden por orden\n",
        "| Qué se compara | Órdenes | Correctas | Acierto |\n|---|---|---|---|",
    ]
    for r in res["orders"].itertuples():
        out.append(f"| {r.check} | {_n(r.orders)} | {_n(r.correct)} | {_n(r.accuracy_pct, 2)} % |")
    am = res["asset_month"]
    out += [
        "\nEl componente inferido de la descripción no acierta siempre: en el 5 % de los correctivos el técnico describe otro componente distinto del que codificó "
        "(vio saltar la protección del motor y el daño era del contactor). Es la misma cifra que da comparar el diccionario contra los componentes que sí están registrados, "
        "una revisión que se puede hacer en una planta real sin tener la verdad.\n",
        "## 4. Por máquina y por mes\n",
        f"En {_n(am['rows'])} combinaciones de máquina y mes, el número de fallas coincide exactamente en el {_n(am['failures_exact_pct'], 1)} % y con diferencia de una como máximo en el {_n(am['failures_within_1_pct'], 1)} %. "
        f"Las horas de paro no programado tienen un error absoluto medio de {_n(am['unplanned_hours_mae'], 2)} horas por máquina y mes (correlación de {_n(am['unplanned_hours_corr'], 4)}).\n",
        "| Clase | Fallas (limpio) | Fallas (verdad) | MTBF limpio (h) | MTBF verdad (h) | Error del MTBF | Disponibilidad limpia | Disponibilidad verdad |\n|---|---|---|---|---|---|---|---|",
    ]
    for r in res["classes"].itertuples():
        out.append(f"| {r.class_id} | {_n(r.failures_clean)} | {_n(r.failures_true)} | {_n(r.mtbf_clean)} | {_n(r.mtbf_true)} | {_n(r.mtbf_error_pct, 2)} % | {_n(r.availability_clean, 2)} % | {_n(r.availability_true, 2)} % |")
    out += [
        "\n## 5. Errores sembrados y errores encontrados\n",
        "El simulador anota cada error que introduce (`data/truth/injected_errors.csv`). Al lado, lo que encontró cada regla.\n",
        "| Regla | Problema | Sembrados | Encontrados | Diferencia |\n|---|---|---|---|---|",
    ]
    for r in res["injected"].itertuples():
        out.append(f"| {r.rule_id} | {r.issue} | {_n(r.injected)} | {_n(r.detected)} | {r.difference:+d} |")
    out += [
        "\nLas diferencias tienen explicación:\n",
        "- **R03 + R04, menos encontrados.** Una de las variantes sembradas quita el cero inicial (`PH-07` pasa a `PH-7`). En `PH-10` o `IN-10` no hay cero que quitar: "
        "el código queda igual y no hay nada que detectar.",
        "- **R14, menos encontradas.** Son copias de salidas sin orden. Sin el número de orden, una copia no se distingue de dos salidas reales del mismo repuesto "
        "el mismo día, así que se dejan.",
        "- **R16 y R17, más encontradas.** El simulador anota el error una vez por salida, pero esa salida puede traer además una devolución o una copia, "
        "y el número mal escrito o vacío aparece en dos líneas.\n",
        "## 6. Qué no demuestra esta validación\n",
        "Los datos son simulados y el diccionario de palabras clave sale del mismo vocabulario que usa el simulador, así que estos aciertos son un techo. "
        "En una planta real el diccionario se construye leyendo las descripciones que no coinciden (consulta 12), la regla R11 sería una heurística con falsos positivos "
        "y no habría una verdad contra la cual medir: quedarían las pruebas de dbt, la conciliación con producción y la revisión con la gente de mantenimiento.\n",
    ]
    path.write_text("\n".join(out), encoding="utf-8", newline="\n")
