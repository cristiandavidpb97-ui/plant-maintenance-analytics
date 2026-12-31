"""Generated parts of the Power BI kit: the Power Query code of every table, the relationships of the
model and the numbers the finished report must show. They are written from the exported files, so the
kit cannot drift from the data."""

from __future__ import annotations

import json

import pandas as pd

from . import paths

KIT = paths.ROOT / "powerbi"

# tables loaded into Power BI (reporting tables that DAX can compute from the facts are left out)
TABLES = ["dim_date", "dim_asset", "dim_shift", "dim_component", "dim_failure_mode", "dim_order_type", "dim_technician", "dim_part",
          "dim_pm_plan", "fct_work_orders", "fct_asset_shift", "fct_parts_usage", "fct_production_stops", "fct_pm_compliance",
          "kpi_backlog_week", "dq_rule_results", "dq_validation"]

DATE_COLUMNS = {"date_day", "month_start", "week_start", "install_date", "retire_date", "executed_date", "scheduled_date"}
TIME_COLUMNS = {"created_at", "reported_at", "started_at", "finished_at", "ended_at"}

# (many side, column) -> (one side, column)
RELATIONSHIPS = [
    ("fct_work_orders", "date_day", "dim_date", "date_day"), ("fct_work_orders", "asset_id", "dim_asset", "asset_id"),
    ("fct_work_orders", "shift_id", "dim_shift", "shift_id"), ("fct_work_orders", "order_type", "dim_order_type", "order_type"),
    ("fct_work_orders", "component_id", "dim_component", "component_id"), ("fct_work_orders", "failure_mode_id", "dim_failure_mode", "failure_mode_id"),
    ("fct_work_orders", "technician_id", "dim_technician", "technician_id"),
    ("fct_asset_shift", "date_day", "dim_date", "date_day"), ("fct_asset_shift", "asset_id", "dim_asset", "asset_id"),
    ("fct_asset_shift", "shift_id", "dim_shift", "shift_id"),
    ("fct_parts_usage", "date_day", "dim_date", "date_day"), ("fct_parts_usage", "asset_id", "dim_asset", "asset_id"),
    ("fct_parts_usage", "part_code", "dim_part", "part_code"),
    ("fct_production_stops", "date_day", "dim_date", "date_day"), ("fct_production_stops", "asset_id", "dim_asset", "asset_id"),
    ("fct_production_stops", "shift_id", "dim_shift", "shift_id"),
    ("fct_pm_compliance", "date_day", "dim_date", "date_day"), ("fct_pm_compliance", "asset_id", "dim_asset", "asset_id"),
    ("fct_pm_compliance", "plan_code", "dim_pm_plan", "plan_code"),
    ("kpi_backlog_week", "week_start", "dim_date", "date_day"),
]


M_TYPES = {"text": "type text", "integer": "Int64.Type", "decimal": "type number", "money": "Currency.Type",
           "boolean": "type logical", "date": "type date", "datetime": "type datetime"}


def m_type(column: str, series: pd.Series, declared: dict[str, str]) -> str:
    """Power Query type of a column: the type the model declares (exports/powerbi/schema.json) or, for the
    files that do not come from the warehouse, a guess from the values."""
    if column in declared:
        return M_TYPES[declared[column]]
    if column in DATE_COLUMNS:
        return "type date"
    if column in TIME_COLUMNS:
        return "type datetime"
    values = series.dropna()
    if pd.api.types.is_bool_dtype(series) or (len(values) and values.astype(str).str.lower().isin(["true", "false"]).all()):
        return "type logical"
    if pd.api.types.is_integer_dtype(series):
        return "Int64.Type"
    if pd.api.types.is_float_dtype(series):
        return "type number"
    return "type text"


def m_query_lines(name: str, declared: dict | None = None) -> list[str]:
    """The Power Query code of one table (from `let` to `Tipos`): the same text for the kit and for the PBIP."""
    if declared is None:
        declared = json.loads((paths.EXPORTS / "schema.json").read_text(encoding="utf-8")).get(name, {})
    df = pd.read_csv(paths.EXPORTS / f"{name}.csv")
    types = [f'            {{"{c}", {m_type(c, df[c], declared)}}}' + ("," if i < len(df.columns) - 1 else "")
             for i, c in enumerate(df.columns)]
    return [
        "let",
        f'    Origen = Csv.Document(File.Contents(CarpetaDatos & "\\{name}.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),",
        "    Tipos = Table.TransformColumnTypes(",
        "        Encabezados,",
        "        {",
        *types,
        "        },",
        '        "en-US"',
        "    )",
        "in",
        "    Tipos",
    ]


def write_m_queries() -> None:
    parts = [
        "// Power Query (M) de cada tabla del modelo. Generado por `python -m pma powerbi`.",
        "//",
        "// 1. En Power BI Desktop: Inicio > Transformar datos > Administrar parámetros > Nuevo parámetro.",
        "//    Nombre: CarpetaDatos   Tipo: Texto   Valor actual: la ruta de la carpeta exports\\powerbi de tu copia del repositorio,",
        "//    por ejemplo  C:\\Users\\cristian\\plant-maintenance-analytics\\exports\\powerbi",
        "// 2. Para cada tabla: Nuevo origen > Consulta en blanco > Editor avanzado, pega el bloque y cambia el nombre",
        "//    de la consulta por el que aparece en el comentario (dim_date, fct_work_orders...).",
        "//",
        "// Los archivos usan coma como separador, punto decimal, fechas AAAA-MM-DD y codificación UTF-8 (65001).",
        "// Por eso los tipos se asignan con la referencia cultural \"en-US\", sin importar el idioma de tu Windows.",
        "",
    ]
    schema = json.loads((paths.EXPORTS / "schema.json").read_text(encoding="utf-8"))
    for name in TABLES:
        rows = len(pd.read_csv(paths.EXPORTS / f"{name}.csv", usecols=[0]))
        parts += [f"// ===== {name}  ({rows:,} filas)".replace(",", "."), *m_query_lines(name, schema.get(name, {})), ""]
    (KIT / "consultas_M.pq").write_text("\n".join(parts), encoding="utf-8", newline="\n")


def write_relationships() -> None:
    rows = [{"tabla_de_hechos": a, "columna": b, "dimension": c, "columna_de_la_dimension": d, "cardinalidad": "Varios a uno (*:1)",
             "direccion_del_filtro": "Única (la dimensión filtra a la tabla de hechos)"} for a, b, c, d in RELATIONSHIPS]
    pd.DataFrame(rows).to_csv(KIT / "relaciones.csv", index=False, lineterminator="\n")


def expected_values() -> pd.DataFrame:
    """The measures of medidas.dax computed here with pandas, for several filter contexts."""
    wo = pd.read_csv(paths.EXPORTS / "fct_work_orders.csv", parse_dates=["date_day"])
    sh = pd.read_csv(paths.EXPORTS / "fct_asset_shift.csv", parse_dates=["date_day"])
    pu = pd.read_csv(paths.EXPORTS / "fct_parts_usage.csv", parse_dates=["date_day"])
    pm = pd.read_csv(paths.EXPORTS / "fct_pm_compliance.csv", parse_dates=["date_day"])
    assets = pd.read_csv(paths.EXPORTS / "dim_asset.csv")
    types = pd.read_csv(paths.EXPORTS / "dim_order_type.csv")
    for col in ("is_failure", "is_repeat_failure"):
        wo[col] = wo[col].astype(str).str.lower() == "true"
    reactive = set(types.loc[types.work_group == "REACTIVO", "order_type"])
    injection = set(assets.loc[assets.area_name_es == "Inyección", "asset_id"])
    contexts = {
        "Sin filtros": (None, None),
        "Año = 2025": (2025, None),
        "Área = Inyección": (None, injection),
        "Área = Inyección y Año = 2025": (2025, injection),
        "Máquina = PH-07": (None, {"PH-07"}),
    }
    rows = []
    for label, (year, ids) in contexts.items():
        def cut(df, year=year, ids=ids):
            out = df if year is None else df[df.date_day.dt.year == year]
            return out if ids is None else out[out.asset_id.isin(ids)]

        w, s, p, c = cut(wo), cut(sh), cut(pu), cut(pm)
        fail = w[w.is_failure]
        done = c[c.outcome != "PENDIENTE"]
        parts_cost = w.parts_cost.sum() + p.loc[p.order_match != "OK", "line_cost"].sum()
        maintenance = w.labour_cost.sum() + parts_cost + w.external_cost.sum()
        values = {
            "Órdenes": (len(w), "0"),
            "Fallas": (len(fail), "0"),
            "Horas programadas": (s.scheduled_hours.sum(), "0"),
            "Horas de operación": (s.operating_hours.sum(), "0"),
            "Horas de paro no programado": (s.unplanned_down_hours.sum(), "0"),
            "Disponibilidad": (100 * s.operating_hours.sum() / s.scheduled_hours.sum(), "0.00 %"),
            "MTBF (h)": (s.operating_hours.sum() / len(fail), "0.0"),
            "MTTR (h)": (fail.repair_hours.mean(), "0.00"),
            "Mediana de reparación (h)": (fail.repair_hours.median(), "0.00"),
            "Fallas por 1.000 h": (1000 * len(fail) / s.operating_hours.sum(), "0.00"),
            "% fallas repetidas": (100 * fail.is_repeat_failure.mean(), "0.0 %"),
            "Costo de mantenimiento": (maintenance, "0"),
            "Producción perdida": (w.downtime_cost.sum(), "0"),
            "% trabajo reactivo": (100 * w.loc[w.order_type.isin(reactive), "labour_hours"].sum() / w.labour_hours.sum(), "0.0 %"),
            "Cumplimiento del preventivo": (100 * (done.outcome == "A_TIEMPO").mean(), "0.0 %"),
            "Preventivos omitidos": ((c.outcome == "OMITIDO").sum(), "0"),
            "Órdenes abiertas": (w.status.isin(["ABIERTA", "EN_ESPERA_REPUESTO"]).sum(), "0"),
        }
        for measure, (value, fmt) in values.items():
            decimals = 0 if fmt == "0" else len(fmt.split(".")[1].replace(" %", ""))
            rows.append({"filtros": label, "medida": measure, "valor_esperado": round(float(value), decimals), "formato": fmt})
    return pd.DataFrame(rows)


def write_all() -> list:
    KIT.mkdir(parents=True, exist_ok=True)
    write_m_queries()
    write_relationships()
    expected_values().to_csv(KIT / "valores_esperados.csv", index=False, lineterminator="\n")
    return [KIT / "consultas_M.pq", KIT / "relaciones.csv", KIT / "valores_esperados.csv"]
