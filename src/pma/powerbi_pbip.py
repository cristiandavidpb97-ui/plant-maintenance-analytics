"""The Power BI report as code: a Power BI project (PBIP) that Power BI Desktop opens without building anything by hand.

    powerbi/mantenimiento_planta.pbip
    powerbi/mantenimiento_planta.SemanticModel/   the model in TMDL: the 17 tables of exports/powerbi, the measure
                                                  table, 20 relationships and 37 measures
    powerbi/mantenimiento_planta.Report/          the report in PBIR: the three pages of the mock-ups

Everything is written from the same sources as the hand-made kit (exports/powerbi/*.csv and schema.json, the
relationships of powerbi_kit and the measures of medidas.dax), so the project cannot drift from the guide or from
the data. pbip_check.py validates the result against Microsoft's JSON schemas and checks every reference.

    python scripts/pbip.py                      write it (with the data folder of this copy on Windows) and check it
    python scripts/pbip.py --carpeta D:\\x\\exports\\powerbi   the same with another data folder

The project opens without data (it carries no cache): press Refresh. It reads the CSV files from the folder in the
parameter CarpetaDatos, by default C:\\datos\\plant-maintenance-analytics\\exports\\powerbi, or change the parameter in
Power BI (Transformar datos > Editar parámetros). The pipeline does not rewrite the project: its `powerbi` step only says
when the project no longer matches the data. A project saved by Power BI Desktop is not overwritten without --forzar.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid
from pathlib import Path

import pandas as pd

from . import paths, powerbi_kit

NAME = "mantenimiento_planta"
OUT = paths.ROOT / "powerbi"
DEFAULT_FOLDER = r"C:\datos\plant-maintenance-analytics\exports\powerbi"  # the folder GUIA_POWERBI.md suggests
BASE_THEME = "CY24SU10"  # the base theme Power BI Desktop writes next to every report (powerbi/recursos)
CUSTOM_THEME = "tema_pma.json"
MEASURES_TABLE = "Medidas"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
SCHEMAS = {
    "pbip": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json",
    "pbir": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json",
    "pbism": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json",
    "platform": f"{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json",
    "version": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json",
    "report": f"{SCHEMA}/item/report/definition/report/1.2.0/schema.json",
    "pages": f"{SCHEMA}/item/report/definition/pagesMetadata/1.0.0/schema.json",
    "page": f"{SCHEMA}/item/report/definition/page/1.3.0/schema.json",
    "visual": f"{SCHEMA}/item/report/definition/visualContainer/1.5.0/schema.json",
}

_NAMESPACE = uuid.UUID("6f3a7c2e-1d4b-4e8a-9c55-2b7d0e9f4a11")


def _uuid(*parts: str) -> str:
    """Stable identifiers: regenerating the project gives the same files."""
    return str(uuid.uuid5(_NAMESPACE, "/".join(parts)))


def _hexid(*parts: str) -> str:
    return hashlib.sha1("/".join(parts).encode("utf-8")).hexdigest()[:20]


# ------------------------------------------------------------------------------------------------ model
# Power Query type -> (TMDL data type, format string). Formats follow the guide (GUIA_POWERBI.md, paso 4).
TMDL_TYPES = {
    "type text": ("string", None),
    "Int64.Type": ("int64", "0"),
    "type number": ("double", "#,0.00"),
    "Currency.Type": ("decimal", "#,0"),
    "type logical": ("boolean", None),
    "type date": ("dateTime", "Short Date"),
    "type datetime": ("dateTime", "General Date"),
}

# columns shown sorted by another one (Ordenar por columna)
SORT_BY = {
    ("dim_date", "month_name_es"): "month_number",
    ("dim_date", "day_name_es"): "day_of_week",
    ("dim_shift", "shift_name_es"): "sort_order",
    ("dim_order_type", "order_type_name_es"): "sort_order",
    ("dq_validation", "metric_name"): "sort_order",
}

# columns whose format differs from the default of their type
COLUMN_FORMATS = {
    **{("dq_validation", c): "#,0.0" for c in ("naive_value", "clean_value", "true_value", "naive_error_pct", "clean_error_pct")},
    ("dq_rule_results", "share_affected"): "0.0%",
}

# numeric columns that are labels, not quantities: never summed
NOT_SUMMED = {"priority", "sort_order", "year_number", "quarter_number", "month_number", "year_month", "iso_week",
              "day_of_week", "interval_days", "tolerance_days", "lead_time_days"}

# measure formats (GUIA_POWERBI.md, paso 4)
PERCENT = "0.0%;-0.0%;0.0%"
FORMATS = {
    **{m: PERCENT for m in ("Disponibilidad", "Tiempo perdido por mantenimiento", "% fallas repetidas", "% trabajo reactivo",
                            "Cumplimiento del preventivo", "% acumulado del costo", "% del tiempo perdido")},
    **{m: "#,0.0" for m in ("MTTR (h)", "Mediana de reparación (h)", "Horas de producción perdidas por falla")},
    "Fallas por 1.000 h": "#,0.00",
}
DEFAULT_MEASURE_FORMAT = "#,0"  # MTBF, response time, costs, orders, failures, hours and counts


def read_measures(path: Path | None = None) -> list[dict]:
    """The measures of medidas.dax: name, DAX expression, display folder (the section of the file) and the comment
    above them, which becomes the description."""
    text = (path or powerbi_kit.KIT / "medidas.dax").read_text(encoding="utf-8")
    block = re.search(r"^DEFINE\b(.*?)^EVALUATE\b", text, flags=re.S | re.M)
    if block is None:
        raise ValueError("medidas.dax: no DEFINE ... EVALUATE block")
    body = block.group(1)
    measures: list[dict] = []
    folder, comments, current, level = None, [], None, 0
    for line in body.splitlines():
        s = line.strip()
        indent = len(line) - len(line.lstrip())
        m = re.match(r"MEASURE " + MEASURES_TABLE + r"\[(.+?)\] =(.*)$", s)
        if m:
            current = {"name": m.group(1), "lines": [m.group(2).strip()] if m.group(2).strip() else [],
                       "folder": folder, "description": " ".join(comments)}
            measures.append(current)
            comments, level = [], indent
        elif s.startswith("//") and current is not None and indent > level:
            current["lines"].append(line.rstrip())  # a comment inside the body of a measure stays in its DAX
        elif s.startswith("//"):
            current = None
            section = re.match(r"//\s*-{3,}\s*(.+)$", s)
            if section:
                folder, comments = section.group(1).strip(), []
            else:
                comments.append(s.lstrip("/").strip())
        elif s and current is not None:
            current["lines"].append(line.rstrip())
    for m in measures:
        lines = m.pop("lines")
        head, rest = (lines[0], lines[1:]) if lines and not lines[0].startswith(" ") else ("", lines)
        indent = min((len(x) - len(x.lstrip()) for x in rest if x.strip()), default=0)
        m["expression"] = "\n".join(([head] if head else []) + [x[indent:] for x in rest]).strip()
        m["format"] = FORMATS.get(m["name"], DEFAULT_MEASURE_FORMAT)
    return measures


def table_columns(name: str) -> list[dict]:
    """Columns of a table as the model declares them: the same types as consultas_M.pq."""
    schema = json.loads((paths.EXPORTS / "schema.json").read_text(encoding="utf-8"))
    df = pd.read_csv(paths.EXPORTS / f"{name}.csv")
    hidden = {c for f, c, _, _ in powerbi_kit.RELATIONSHIPS if f == name}
    summed_table = name.startswith(("fct_", "kpi_")) or name == "dq_rule_results"
    cols = []
    for c in df.columns:
        mtype = powerbi_kit.m_type(c, df[c], schema.get(name, {}))
        dtype, fmt = TMDL_TYPES[mtype]
        fmt = COLUMN_FORMATS.get((name, c), fmt)
        numeric = dtype in ("int64", "double", "decimal")
        cols.append({"name": c, "m_type": mtype, "dataType": dtype, "format": fmt,
                     "summarizeBy": "sum" if numeric and summed_table and c not in NOT_SUMMED else "none",
                     "hidden": c in hidden, "sortBy": SORT_BY.get((name, c)),
                     "isKey": (name, c) == ("dim_date", "date_day"), "isDate": mtype == "type date"})
    return cols


def _quote(name: str) -> str:
    """TMDL object name: quoted unless it is a plain identifier."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


def tmdl_table(name: str) -> str:
    cols = table_columns(name)
    out = [f"table {name}", f"\tlineageTag: {_uuid('table', name)}"]
    if name == "dim_date":
        out.append("\tdataCategory: Time")
    out.append("")
    for c in cols:
        out.append(f"\tcolumn {_quote(c['name'])}")
        out.append(f"\t\tdataType: {c['dataType']}")
        if c["hidden"]:
            out.append("\t\tisHidden")
        if c["isKey"]:
            out.append("\t\tisKey")
        if c["format"]:
            out.append(f"\t\tformatString: {c['format']}")
        out.append(f"\t\tlineageTag: {_uuid('column', name, c['name'])}")
        out.append(f"\t\tsummarizeBy: {c['summarizeBy']}")
        out.append(f"\t\tsourceColumn: {c['name']}")
        if c["sortBy"]:
            out.append(f"\t\tsortByColumn: {c['sortBy']}")
        out.append("")
        if c["sortBy"]:
            out += ["\t\tchangedProperty = SortByColumn", ""]
        if c["hidden"]:
            out += ["\t\tchangedProperty = IsHidden", ""]
        chosen = c["summarizeBy"] == "none" and c["dataType"] in ("int64", "double", "decimal")
        out += [f"\t\tannotation SummarizationSetBy = {'User' if chosen else 'Automatic'}", ""]
        if c["isDate"]:
            out += ["\t\tannotation UnderlyingDateTimeDataType = Date", ""]
    out += [f"\tpartition {name} = m", "\t\tmode: import", "\t\tsource ="]
    out += ["\t\t\t\t" + line for line in powerbi_kit.m_query_lines(name)]
    out += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(out)


def tmdl_measures_table(measures: list[dict]) -> str:
    out = [f"table {MEASURES_TABLE}", f"\tlineageTag: {_uuid('table', MEASURES_TABLE)}", ""]
    for m in measures:
        if m["description"]:
            out.append(f"\t/// {m['description']}")
        expr = m["expression"]
        if "\n" in expr:
            out.append(f"\tmeasure {_quote(m['name'])} =")
            out += ["\t\t\t" + line for line in expr.splitlines()]
        else:
            out.append(f"\tmeasure {_quote(m['name'])} = {expr}")
        out.append(f"\t\tformatString: {m['format']}")
        if m["folder"]:
            out.append(f"\t\tdisplayFolder: {m['folder']}")
        out.append(f"\t\tlineageTag: {_uuid('measure', m['name'])}")
        out.append("")
    # the measure table the way Desktop writes it: a calculated table {0} whose only column is hidden
    out += [
        "\tcolumn Value",
        "\t\tisHidden",
        "\t\tformatString: 0",
        f"\t\tlineageTag: {_uuid('column', MEASURES_TABLE, 'Value')}",
        "\t\tsummarizeBy: none",
        "\t\tisNameInferred",
        "\t\tsourceColumn: [Value]",
        "",
        "\t\tchangedProperty = IsHidden",
        "",
        "\t\tannotation SummarizationSetBy = Automatic",
        "",
        f"\tpartition {MEASURES_TABLE} = calculated",
        "\t\tmode: import",
        "\t\tsource = {0}",
        "",
    ]
    return "\n".join(out)


def tmdl_relationships() -> str:
    out = []
    for f, fc, d, dc in powerbi_kit.RELATIONSHIPS:
        out += [f"relationship {_uuid('relationship', f, fc, d, dc)}", f"\tfromColumn: {f}.{fc}", f"\ttoColumn: {d}.{dc}", ""]
    return "\n".join(out)


def tmdl_model(tables: list[str]) -> str:
    order = json.dumps(["CarpetaDatos", *(t for t in tables if t != MEASURES_TABLE)], ensure_ascii=False)
    out = [
        "model Model",
        "\tculture: es-CO",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tsourceQueryCulture: es-CO",
        "\tdataAccessOptions",
        "\t\tlegacyRedirects",
        "\t\treturnErrorValuesAsNull",
        "",
        "annotation __PBI_TimeIntelligenceEnabled = 0",
        "",
        f"annotation PBI_QueryOrder = {order}",
        "",
    ]
    out += [f"ref table {t}" for t in tables]
    out.append("")
    return "\n".join(out)


def tmdl_expressions(folder: str) -> str:
    return "\n".join([
        f'expression CarpetaDatos = "{folder}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
        f"\tlineageTag: {_uuid('expression', 'CarpetaDatos')}",
        "",
        "\tannotation PBI_ResultType = Text",
        "",
    ])


# ------------------------------------------------------------------------------------------------ report
def lit(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


def text_lit(text: str) -> dict:
    return lit("'" + text.replace("'", "''") + "'")


def col(table: str, column: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}


def mea(measure: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": MEASURES_TABLE}}, "Property": measure}}


def total(table: str, column: str) -> dict:
    """Sum of a column (an implicit measure)."""
    return {"Aggregation": {"Expression": col(table, column), "Function": 0}}


def proj(field: dict, label: str | None = None, active: bool = False) -> dict:
    kind = next(iter(field))
    if kind == "Aggregation":
        inner = field["Aggregation"]["Expression"]["Column"]
        entity, prop = inner["Expression"]["SourceRef"]["Entity"], inner["Property"]
        query_ref, native = f"Sum({entity}.{prop})", f"Suma de {prop}"
    else:
        entity, prop = field[kind]["Expression"]["SourceRef"]["Entity"], field[kind]["Property"]
        query_ref, native = f"{entity}.{prop}", prop
    p = {"field": field, "queryRef": query_ref, "nativeQueryRef": native}
    if active:
        p["active"] = True
    if label and label != prop:
        p["displayName"] = label
    return p


def sort(field: dict, descending: bool = True) -> dict:
    """A sort chosen on purpose (no isDefaultSort, which lets Power BI replace it when the fields change)."""
    return {"sort": [{"field": field, "direction": "Descending" if descending else "Ascending"}]}


def container_style(title: str | None = None, padding: int = 12) -> dict:
    style = {"padding": [{"properties": {k: lit(f"{padding}D") for k in ("top", "bottom", "left", "right")}}]}
    style["title"] = [{"properties": {"show": lit("true" if title else "false"), **({"text": text_lit(title)} if title else {})}}]
    return style


def in_filter(table: str, column: str, values: list[str], exclude: bool = False) -> dict:
    """A basic filter on a column: the values to keep (or, with exclude, to leave out)."""
    condition = {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": column}}],
                        "Values": [[{"Literal": {"Value": "'" + v.replace("'", "''") + "'"}}] for v in values]}}
    if exclude:
        condition = {"Not": {"Expression": condition}}
    return {"name": "", "field": col(table, column), "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}], "Where": [{"Condition": condition}]}}


class Page:
    WIDTH, HEIGHT, MARGIN, GAP = 1280, 720, 24, 12

    def __init__(self, key: str, title: str, subtitle: str):
        self.key, self.title, self.subtitle = key, title, subtitle
        self.name = _hexid("page", key)
        self.visuals: list[dict] = []
        self.textbox()

    def add(self, key: str, x: int, y: int, w: int, h: int, visual: dict, filters: list | None = None) -> None:
        z = len(self.visuals) * 1000
        container = {"$schema": SCHEMAS["visual"], "name": _hexid("visual", self.key, key),
                     "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z}, "visual": visual}
        if filters:
            used = {json.dumps(p["field"], sort_keys=True)
                    for role in visual.get("query", {}).get("queryState", {}).values() for p in role["projections"]}
            for i, f in enumerate(filters):
                f["name"] = _hexid("filter", self.key, key, str(i))  # unique across the report
                # on a field of the visual, the filter goes on the card Power BI already shows for it
                f["howCreated"] = "Auto" if json.dumps(f["field"], sort_keys=True) in used else "User"
            container["filterConfig"] = {"filters": filters}
        self.visuals.append(container)

    def textbox(self) -> None:
        paragraphs = [
            {"textRuns": [{"value": self.title, "textStyle": {"fontWeight": "bold", "fontSize": "20pt", "color": "#1F2933"}}]},
            {"textRuns": [{"value": self.subtitle, "textStyle": {"fontSize": "11pt", "color": "#52606D"}}]},
        ]
        visual = {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]},
                  "visualContainerObjects": {"background": [{"properties": {"show": lit("false")}}],
                                             "border": [{"properties": {"show": lit("false")}}],
                                             "title": [{"properties": {"show": lit("false")}}]},  # the theme turns titles on
                  "drillFilterOtherVisuals": True}
        self.add("titulo", self.MARGIN, 8, 740, 64, visual)

    def slicers(self, fields: list[tuple[str, str, str]]) -> None:
        w = 150
        x = self.WIDTH - self.MARGIN - len(fields) * w - (len(fields) - 1) * self.GAP
        for table, column, label in fields:
            visual = {"visualType": "slicer",
                      "query": {"queryState": {"Values": {"projections": [proj(col(table, column), label, active=True)]}},
                                "sortDefinition": sort(col(table, column), descending=False)},
                      "objects": {"data": [{"properties": {"mode": lit("'Dropdown'")}}]},
                      "visualContainerObjects": container_style(None, padding=0),
                      "drillFilterOtherVisuals": True}
            self.add(f"segmentador_{column}", x, 12, w, 60, visual)
            x += w + self.GAP

    def cards(self, items: list[tuple[str, str, bool]]) -> None:
        n = len(items)
        w = (self.WIDTH - 2 * self.MARGIN - (n - 1) * self.GAP) // n
        for i, (measure, label, millions) in enumerate(items):
            labels = {"fontSize": lit("22D")}
            if millions:
                labels.update({"labelDisplayUnits": lit("1000000D"), "labelPrecision": lit("0L")})
            visual = {"visualType": "card",
                      "query": {"queryState": {"Values": {"projections": [proj(mea(measure), label)]}}},
                      "objects": {"labels": [{"properties": labels}]},
                      "visualContainerObjects": container_style(None),
                      "drillFilterOtherVisuals": True}
            self.add(f"tarjeta_{i}", self.MARGIN + i * (w + self.GAP), 80, w, 84, visual)

    def chart(self, key: str, slot: tuple[int, int, int, int], visual_type: str, title: str, roles: dict,
              sort_def: dict | None = None, filters: list | None = None, labels: bool = False, legend: bool = False,
              millions: bool = False) -> None:
        """millions: the values are pesos and the labels and the value axis show them in millions."""
        objects = {}
        units = {"labelDisplayUnits": lit("1000000D"), "labelPrecision": lit("0L")} if millions else {}
        if labels:
            objects["labels"] = [{"properties": {"show": lit("true"), **units}}]
        if visual_type in ("lineChart", "clusteredBarChart", "columnChart"):
            objects["categoryAxis"] = [{"properties": {"showAxisTitle": lit("false")}}]
            axis_units = {"labelDisplayUnits": lit("1000000D")} if millions else {}
            objects["valueAxis"] = [{"properties": {"showAxisTitle": lit("false"), **axis_units}}]
        if legend:
            objects["legend"] = [{"properties": {"show": lit("true"), "position": lit("'Top'"), "showTitle": lit("false")}}]
        query = {"queryState": {role: {"projections": items} for role, items in roles.items()}}
        if sort_def:
            query["sortDefinition"] = sort_def
        visual = {"visualType": visual_type, "query": query, "objects": objects,
                  "visualContainerObjects": container_style(title), "drillFilterOtherVisuals": True}
        x, y, w, h = slot
        self.add(key, x, y, w, h, visual, filters)

    def json(self) -> dict:
        return {"$schema": SCHEMAS["page"], "name": self.name, "displayName": self.title, "displayOption": "FitToPage",
                "height": self.HEIGHT, "width": self.WIDTH}


def _grid(row: int, left: int | None = None) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    """The two slots of a row of the page: left and right. left: width of the left one (default: half)."""
    full = Page.WIDTH - 2 * Page.MARGIN
    lw = left or (full - Page.GAP) // 2
    rw = full - Page.GAP - lw
    y, h = (176, 262) if row == 1 else (450, 258)
    return (Page.MARGIN, y, lw, h), (Page.MARGIN + lw + Page.GAP, y, rw, h)


def top_rules(n: int = 7) -> list[str]:
    """The data problems with most rows affected, as in the mock-up: without R19 and R21, which are not errors the model
    repairs but the reconciliation between production and maintenance (docs/CALIDAD_DE_DATOS.md)."""
    rules = pd.read_csv(paths.EXPORTS / "dq_rule_results.csv")
    rules = rules[~rules.rule_id.isin(["R19", "R21"]) & (rules.rows_affected > 0)]
    return list(rules.sort_values(["rows_affected", "rule_id"], ascending=[False, True]).rule_id.head(n))


# the indicators of the mock-up's table "sin limpiar y con el modelo limpio" (orders and preventive compliance stay out)
QUALITY_METRICS = ("failures", "mttr_hours", "unplanned_downtime_hours", "mtbf_hours", "availability", "maintenance_cost")

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
          "diciembre"]


def period() -> str:
    """The months the data covers, for the subtitle of the first page: «enero de 2024 a octubre de 2026»."""
    days = pd.to_datetime(pd.read_csv(paths.EXPORTS / "dim_date.csv", usecols=["date_day"]).date_day)
    first, last = days.min(), days.max()
    return f"{MONTHS[first.month - 1]} de {first.year} a {MONTHS[last.month - 1]} de {last.year}"


def pages() -> list[Page]:
    """The three pages of GUIA_POWERBI.md (paso 6), laid out like the mock-ups in powerbi/mockups."""
    p1 = Page("confiabilidad", "Confiabilidad de la planta",
              f"Autopartes del Altiplano (planta ficticia, datos simulados) · {period()}")
    p1.slicers([("dim_date", "year_number", "Año"), ("dim_asset", "area_name_es", "Área"), ("dim_asset", "criticality", "Criticidad")])
    p1.cards([("Disponibilidad", "Disponibilidad", False), ("MTBF (h)", "MTBF (h)", False), ("MTTR (h)", "MTTR (h)", False),
              ("Fallas", "Fallas", False), ("Horas de paro no programado", "Paro no programado (h)", False),
              ("Cumplimiento del preventivo", "Cumplimiento del preventivo", False)])
    a, b = _grid(1)
    p1.chart("mtbf_movil", a, "lineChart", "MTBF, promedio móvil de 3 meses (h)",
             {"Category": [proj(col("dim_date", "month_start"), "Mes", active=True)], "Y": [proj(mea("MTBF 3 meses (h)"))]},
             sort(col("dim_date", "month_start"), descending=False))
    p1.chart("tiempo_perdido_area", b, "clusteredBarChart", "Tiempo perdido por mantenimiento, por área (% del tiempo programado)",
             {"Category": [proj(col("dim_asset", "area_name_es"), "Área", active=True)], "Y": [proj(mea("Tiempo perdido por mantenimiento"))]},
             sort(mea("Tiempo perdido por mantenimiento")), labels=True)
    a, b = _grid(2, left=480)
    p1.chart("fallas_sistema", a, "clusteredBarChart", "Fallas por sistema",
             {"Category": [proj(col("dim_component", "system_name_es"), "Sistema", active=True)], "Y": [proj(mea("Fallas"))]},
             sort(mea("Fallas")), filters=[in_filter("dim_component", "system_id", ["ND", "NA"], exclude=True)], labels=True)
    p1.chart("indicadores_clase", b, "tableEx", "Indicadores por clase de máquina",
             {"Values": [proj(col("dim_asset", "class_name_es"), "Clase"), proj(mea("Fallas")), proj(mea("MTBF (h)")),
                         proj(mea("MTTR (h)")), proj(mea("Disponibilidad"))]},
             sort(mea("Fallas")), filters=[in_filter("dim_asset", "asset_id", ["DESCONOCIDO"], exclude=True)])

    p2 = Page("costos", "Costos y malos actores",
              "Costo de mantenimiento y producción perdida por paros no programados · millones de COP")
    p2.slicers([("dim_date", "year_number", "Año"), ("dim_asset", "area_name_es", "Área"), ("dim_asset", "class_name_es", "Clase")])
    p2.cards([("Costo total de las fallas", "Costo total de las fallas", True), ("Costo de mantenimiento", "Costo de mantenimiento", True),
              ("Producción perdida", "Producción perdida", True), ("% trabajo reactivo", "Trabajo reactivo", False),
              ("Costo por hora operada", "Mantenimiento por hora operada (COP)", False)])
    a, b = _grid(1)
    # Every machine, from the most to the least costly. A Top 10 filter on the visual would also cut what ALLSELECTED
    # sees, and the accumulated share would reach 100 % at the tenth machine (GUIA_POWERBI.md explains it).
    p2.chart("pareto", a, "clusteredBarChart", "Pareto del costo por máquina, de la más costosa a la menos (millones de COP)",
             {"Category": [proj(col("dim_asset", "asset_id"), "Máquina", active=True)], "Y": [proj(mea("Costo total de las fallas"))],
              "Tooltips": [proj(mea("% acumulado del costo"))]},
             sort(mea("Costo total de las fallas")), filters=[in_filter("dim_asset", "asset_id", ["DESCONOCIDO"], exclude=True)],
             labels=True, millions=True)
    p2.chart("costo_mes", b, "columnChart", "Costo de mantenimiento por mes (millones de COP)",
             {"Category": [proj(col("dim_date", "month_start"), "Mes", active=True)],
              "Y": [proj(mea("Costo de repuestos"), "Repuestos"), proj(mea("Costo de mano de obra"), "Mano de obra"),
                    proj(mea("Costo de servicios externos"), "Servicios externos")]},
             sort(col("dim_date", "month_start"), descending=False), legend=True, millions=True)
    a, b = _grid(2, left=480)
    p2.chart("dispersion", a, "scatterChart", "Fallas y horas de paro por máquina",
             {"Category": [proj(col("dim_asset", "asset_id"), "Máquina", active=True)], "X": [proj(mea("Fallas"))],
              "Y": [proj(mea("Horas de paro no programado"))], "Size": [proj(mea("Costo total de las fallas"))]},
             filters=[in_filter("dim_asset", "asset_id", ["DESCONOCIDO"], exclude=True)])
    # Without the components that are not one (NO_APLICA: preventive and other planned work; SIN_CLASIFICAR: breakdowns
    # nobody classified) and without the unknown machine, sorted by lost production: the order of the mock-up.
    p2.chart("maquina_componente", b, "tableEx", "Máquina y componente más costosos",
             {"Values": [proj(col("dim_asset", "asset_id"), "Máquina"), proj(col("dim_component", "component_name_es"), "Componente"),
                         proj(mea("Fallas")), proj(mea("Costo de las órdenes"), "Costo de las órdenes (COP)"),
                         proj(mea("Producción perdida"), "Producción perdida (COP)")]},
             sort(mea("Producción perdida")),
             filters=[in_filter("dim_component", "component_id", ["NO_APLICA", "SIN_CLASIFICAR"], exclude=True),
                      in_filter("dim_asset", "asset_id", ["DESCONOCIDO"], exclude=True)])

    p3 = Page("preventivo", "Preventivo, pendientes y calidad de los datos",
              "Cumplimiento del plan preventivo, trabajo pendiente y lo que el modelo reparó en los archivos")
    p3.slicers([("dim_date", "year_number", "Año"), ("dim_asset", "area_name_es", "Área"), ("dim_pm_plan", "plan_name_es", "Plan")])
    p3.cards([("Cumplimiento del preventivo", "Cumplimiento del preventivo", False), ("Preventivos omitidos", "Preventivos omitidos", False),
              ("Órdenes abiertas", "Órdenes abiertas", False)])
    a, b = _grid(1)
    p3.chart("cumplimiento_mes", a, "lineChart", "Cumplimiento del preventivo por mes: Inyección y Estampado",
             {"Category": [proj(col("dim_date", "month_start"), "Mes", active=True)], "Y": [proj(mea("Cumplimiento del preventivo"))],
              "Series": [proj(col("dim_asset", "area_name_es"), "Área")]},
             sort(col("dim_date", "month_start"), descending=False),
             filters=[in_filter("dim_asset", "area_name_es", ["Inyección", "Estampado"])], legend=True)
    p3.chart("pendientes", b, "lineChart", "Trabajo pendiente al final de cada semana (órdenes)",
             {"Category": [proj(col("kpi_backlog_week", "week_start"), "Semana", active=True)], "Y": [proj(mea("Órdenes pendientes"))],
              "Series": [proj(col("kpi_backlog_week", "work_group"), "Grupo")]},
             sort(col("kpi_backlog_week", "week_start"), descending=False), legend=True)
    a, b = _grid(2, left=600)
    p3.chart("sin_limpiar_y_limpios", a, "tableEx", "Indicadores sin limpiar y con el modelo limpio",
             {"Values": [proj(col("dq_validation", "metric_name"), "Indicador"), proj(col("dq_validation", "naive_value"), "Sin limpiar"),
                         proj(col("dq_validation", "clean_value"), "Limpio"), proj(col("dq_validation", "true_value"), "Valor verdadero"),
                         proj(col("dq_validation", "naive_error_pct"), "Error sin limpiar (%)")]},
             sort(col("dq_validation", "metric_name"), descending=False),
             filters=[in_filter("dq_validation", "metric_id", list(QUALITY_METRICS))])
    p3.chart("problemas_datos", b, "clusteredBarChart", "Problemas de datos más frecuentes (filas afectadas)",
             {"Category": [proj(col("dq_rule_results", "rule_name"), "Problema", active=True)],
              "Y": [proj(total("dq_rule_results", "rows_affected"), "Filas afectadas")]},
             sort(total("dq_rule_results", "rows_affected")), filters=[in_filter("dq_rule_results", "rule_id", top_rules())], labels=True)
    return [p1, p2, p3]


def report_json() -> dict:
    return {
        "$schema": SCHEMAS["report"],
        "themeCollection": {
            "baseTheme": {"name": BASE_THEME, "reportVersionAtImport": "5.61", "type": "SharedResources"},
            "customTheme": {"name": CUSTOM_THEME, "reportVersionAtImport": "5.61", "type": "RegisteredResources"},
        },
        "layoutOptimization": "None",
        "resourcePackages": [
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": CUSTOM_THEME, "path": CUSTOM_THEME, "type": "CustomTheme"}]},
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": BASE_THEME, "path": f"BaseThemes/{BASE_THEME}.json", "type": "BaseTheme"}]},
        ],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True},
    }


# ------------------------------------------------------------------------------------------------ writing
def _write(path: Path, content: str | dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(content, ensure_ascii=False, indent=2) + "\n" if isinstance(content, dict) else content
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def local_folder() -> str:
    """The data folder of this copy of the repository on Windows; the documented default elsewhere."""
    return str(paths.EXPORTS.resolve()) if os.name == "nt" else DEFAULT_FOLDER


def current_folder(out: Path | None = None) -> str | None:
    """The value of the CarpetaDatos parameter in the project already written, if there is one."""
    path = (out or OUT) / f"{NAME}.SemanticModel" / "definition" / "expressions.tmdl"
    if not path.exists():
        return None
    m = re.search(r'^expression CarpetaDatos = "([^"]*)"', path.read_text(encoding="utf-8"), flags=re.M)
    return m.group(1) if m else None


class SavedByDesktop(RuntimeError):
    """The project on disk was saved by Power BI Desktop: writing it again would lose those changes."""


def saved_by_desktop(out: Path | None = None) -> bool:
    """Power BI Desktop stamps its version in model.tmdl every time it saves; this module never writes that annotation,
    so writing the project again (with force) or restoring it from git clears the mark."""
    tmdl = (out or OUT) / f"{NAME}.SemanticModel" / "definition" / "model.tmdl"
    return tmdl.exists() and "PBIDesktopVersion" in tmdl.read_text(encoding="utf-8")


def check_folder(folder: str) -> str:
    """The data folder as Power Query needs it: a full Windows path (D:\\... or D:/..., or \\\\server\\share\\...),
    without a separator at the end."""
    folder = folder.strip().rstrip("\\/")
    if '"' in folder or "#(" in folder:
        raise ValueError(f"La carpeta de datos no puede tener comillas ni '#(': {folder}")
    if not re.match(r"([A-Za-z]:[\\/]|\\\\[^\\]+\\)", folder):
        raise ValueError(f"La carpeta de datos debe ser una ruta completa de Windows, como {DEFAULT_FOLDER}: {folder}")
    return folder


def write_all(out: Path | None = None, folder: str | None = None, force: bool = False) -> list[Path]:
    """Write the project. folder: the value of the CarpetaDatos parameter; by default the one the project already has
    (so writing it again does not undo `scripts/pbip.py --carpeta ...`), or DEFAULT_FOLDER. force: write even over a
    project that Power BI Desktop saved."""
    out = out or OUT
    folder = check_folder(folder or current_folder(out) or DEFAULT_FOLDER)
    if not force and saved_by_desktop(out):
        raise SavedByDesktop(
            "Power BI Desktop guardó este proyecto y escribirlo de nuevo borraría esos cambios. Para conservarlos, haz "
            "commit o cópialos antes; para descartarlos, `git restore \"powerbi/mantenimiento_planta.*\"` o "
            "`python scripts/pbip.py --forzar`.")
    model, report = out / f"{NAME}.SemanticModel", out / f"{NAME}.Report"
    for d in (model / "definition", report / "definition"):
        if d.exists():
            shutil.rmtree(d)
    written: list[Path] = []
    w = written.append

    w(_write(out / f"{NAME}.pbip", {"$schema": SCHEMAS["pbip"], "version": "1.0",
                                    "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}}))

    # semantic model
    measures = read_measures()
    tables = list(powerbi_kit.TABLES)
    w(_write(model / "definition.pbism", {"$schema": SCHEMAS["pbism"], "version": "4.1", "settings": {}}))
    w(_write(model / ".platform", {"$schema": SCHEMAS["platform"], "metadata": {"type": "SemanticModel", "displayName": NAME},
                                   "config": {"version": "2.0", "logicalId": _uuid("item", "model")}}))
    w(_write(model / "definition" / "database.tmdl", "database\n\tcompatibilityLevel: 1567\n\n"))
    w(_write(model / "definition" / "model.tmdl", tmdl_model([*tables, MEASURES_TABLE])))
    w(_write(model / "definition" / "expressions.tmdl", tmdl_expressions(folder)))
    w(_write(model / "definition" / "relationships.tmdl", tmdl_relationships()))
    for t in tables:
        w(_write(model / "definition" / "tables" / f"{t}.tmdl", tmdl_table(t)))
    w(_write(model / "definition" / "tables" / f"{MEASURES_TABLE}.tmdl", tmdl_measures_table(measures)))

    # report
    w(_write(report / "definition.pbir", {"$schema": SCHEMAS["pbir"], "version": "4.0",
                                          "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}}))
    w(_write(report / ".platform", {"$schema": SCHEMAS["platform"], "metadata": {"type": "Report", "displayName": NAME},
                                    "config": {"version": "2.0", "logicalId": _uuid("item", "report")}}))
    w(_write(report / "definition" / "version.json", {"$schema": SCHEMAS["version"], "version": "2.0.0"}))
    w(_write(report / "definition" / "report.json", report_json()))
    page_list = pages()
    w(_write(report / "definition" / "pages" / "pages.json",
             {"$schema": SCHEMAS["pages"], "pageOrder": [p.name for p in page_list], "activePageName": page_list[0].name}))
    for p in page_list:
        w(_write(report / "definition" / "pages" / p.name / "page.json", p.json()))
        for v in p.visuals:
            w(_write(report / "definition" / "pages" / p.name / "visuals" / v["name"] / "visual.json", v))
    resources = report / "StaticResources"
    theme = resources / "RegisteredResources" / CUSTOM_THEME
    theme.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(powerbi_kit.KIT / CUSTOM_THEME, theme)
    w(theme)
    base = resources / "SharedResources" / "BaseThemes" / f"{BASE_THEME}.json"
    base.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(powerbi_kit.KIT / "recursos" / "BaseThemes" / f"{BASE_THEME}.json", base)
    w(base)
    return written


def stale_files(out: Path | None = None) -> list[str]:
    """The files of the project on disk that are not what this module writes now: changed, missing, or left over in the
    definition folders. Empty when the project matches the kit and the data."""
    out = out or OUT
    try:
        folder = check_folder(current_folder(out) or DEFAULT_FOLDER)
    except ValueError:  # a folder Power Query cannot use: expressions.tmdl shows up as changed
        folder = DEFAULT_FOLDER
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write_all(out=root, folder=folder, force=True)
        fresh = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    changed = [rel for rel, data in fresh.items() if not (out / rel).is_file() or (out / rel).read_bytes() != data]
    left_over = [p.relative_to(out).as_posix() for folder in (f"{NAME}.Report/definition", f"{NAME}.SemanticModel/definition")
                 if (out / folder).exists() for p in (out / folder).rglob("*") if p.is_file()]
    return sorted(changed) + sorted(set(left_over) - set(fresh))
