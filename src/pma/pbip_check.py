"""Checks of the Power BI project (powerbi_pbip.py) that need neither Power BI Desktop nor Windows.

    python scripts/pbip.py    writes the project and runs these checks

1. The JSON files of the project against Microsoft's published schemas (a copy of the ones it uses, MIT licence, is in
   powerbi/recursos/esquemas, so the check works offline and does not change when Microsoft publishes new versions).
2. The model (TMDL): the layout of the files, the names, the parameter, the relationships (same type at both ends, no two
   active paths between two tables), the sort-by columns, and every table, column and measure the DAX refers to.
3. The report: every field a visual uses exists in the model, each role suits its visual, positions fit the page without
   overlapping, the values of the filters exist in the data and the theme files are where report.json says.
4. The data: each CSV has the columns of its table in the same order, every value converts to the declared type the way
   Power Query will convert it, relationship keys are unique on the one side, a sort-by column has one value per value of
   the column it sorts, and the date table has one row per day with no gaps.

What it cannot check is what only the Power BI engine knows: that the DAX of each measure compiles and gives the expected
values. That is step 7 of the guide, against valores_esperados.csv.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from itertools import combinations
from pathlib import Path

import pandas as pd

from . import paths, powerbi_pbip

SCHEMAS = paths.ROOT / "powerbi" / "recursos" / "esquemas"
SCHEMA_PREFIX = "https://developer.microsoft.com/json-schemas/"
DATA_TYPES = {"string", "int64", "double", "decimal", "dateTime", "boolean"}
FLAGS = {"isHidden", "isKey", "isNameInferred", "isDataTypeInferred", "isDefaultLabel", "isDefaultImage", "isNullable",
         "isUnique", "isPrivate", "showAsVariationsOnly", "excludeFromModelRefresh"}
# the properties TMDL knows for each object (a misspelt one is ignored by nobody: Power BI refuses the file)
PROPERTIES = {
    "table": {"lineageTag", "sourceLineageTag", "dataCategory", "description", "isHidden", "isPrivate", "showAsVariationsOnly",
              "excludeFromModelRefresh", "alternateSourcePrecedence"},
    "column": {"dataType", "formatString", "lineageTag", "sourceLineageTag", "summarizeBy", "sourceColumn", "sortByColumn",
               "displayFolder", "dataCategory", "description", "isHidden", "isKey", "isNameInferred", "isDataTypeInferred",
               "isAvailableInMdx", "isNullable", "isUnique", "isDefaultLabel", "isDefaultImage", "encodingHint", "alignment",
               "sourceProviderType", "displayOrdinal", "keepUniqueRows", "expression", "type"},
    "measure": {"formatString", "displayFolder", "lineageTag", "sourceLineageTag", "description", "isHidden", "dataCategory",
                "dataType", "isSimpleMeasure", "formatStringDefinition", "detailRowsDefinition"},
    "partition": {"mode", "source", "queryGroup", "dataView"},
}
PARSER_KEYS = {"line", "expression", "description_lines", "kind"}  # what read_table adds of its own
SUMMARIZE = {"none", "sum", "min", "max", "count", "average", "distinctCount", "default"}
TIME_INTELLIGENCE = re.compile(r"\b(DATESINPERIOD|DATEADD|SAMEPERIODLASTYEAR|PARALLELPERIOD|DATESYTD|DATESMTD|DATESQTD|TOTALYTD|"
                               r"TOTALMTD|TOTALQTD|PREVIOUSMONTH|PREVIOUSYEAR|NEXTMONTH|NEXTYEAR)\s*\(", re.I)
# formatting objects of the visuals this project uses (a misspelt one would be dropped without a word)
OBJECTS = {"labels", "categoryAxis", "valueAxis", "legend", "data", "general", "categoryLabels", "dataPoint", "lineStyles",
           "markers", "columnHeaders", "values", "grid", "total", "header", "items", "selection", "slider", "wordWrap",
           "plotArea", "bubbles", "zoom", "fillPoint", "colorBorder", "trend", "referenceLine", "y1AxisReferenceLine"}
CONTAINER_OBJECTS = {"title", "subTitle", "background", "border", "padding", "dropShadow", "visualHeader", "visualTooltip",
                     "divider", "spacing", "general", "visualLink", "stylePreset", "lockAspect"}
REQUIRED_ROLES = {"card": {"Values"}, "slicer": {"Values"}, "lineChart": {"Category", "Y"}, "clusteredBarChart": {"Category", "Y"},
                  "columnChart": {"Category", "Y"}, "scatterChart": {"Category", "X", "Y"}, "tableEx": {"Values"}}
ROLES = {
    "card": {"Values"},
    "slicer": {"Values"},
    "lineChart": {"Category", "Y", "Series", "Tooltips"},
    "clusteredBarChart": {"Category", "Y", "Series", "Tooltips"},
    "columnChart": {"Category", "Y", "Series", "Tooltips"},
    "scatterChart": {"Category", "Series", "X", "Y", "Size", "Tooltips"},
    "tableEx": {"Values"},
    "textbox": set(),
}
NAME = r"(?:'(?:[^']|'')+'|[^\s'=.:]+)"


# ------------------------------------------------------------------------------------------------ reading TMDL
def unquote(name: str) -> str:
    name = name.strip()
    return name[1:-1].replace("''", "'") if len(name) > 1 and name[0] == name[-1] == "'" else name


def split_ref(ref: str) -> tuple[str, str]:
    """'table.column', either part quoted."""
    m = re.fullmatch(rf"({NAME})\.({NAME})", ref.strip())
    if not m:
        raise ValueError(f"not a table.column reference: {ref}")
    return unquote(m.group(1)), unquote(m.group(2))


def _depth(line: str) -> int:
    return len(line) - len(line.lstrip("\t"))


def _block(lines: list[str], start: int, depth: int) -> tuple[list[str], int]:
    """The lines from `start` that are indented at least `depth` tabs (blank lines included), and where they end."""
    i = start
    while i < len(lines) and (not lines[i].strip() or _depth(lines[i]) >= depth):
        i += 1
    block = lines[start:i]
    while block and not block[-1].strip():
        block.pop()
        i -= 1
    return block, i


def layout_problems(path: Path) -> list[str]:
    problems = []
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        problems.append(f"{path.name}: empieza con BOM")
    for n, line in enumerate(raw.decode("utf-8").split("\n"), 1):
        if line.startswith(" "):
            problems.append(f"{path.name}:{n}: la sangría debe ser con tabuladores")
        if line.endswith("\r"):
            problems.append(f"{path.name}:{n}: fin de línea de Windows")
    return problems


def read_table(path: Path) -> dict:
    """A table of a TMDL file: columns, measures and partitions with their properties."""
    lines = path.read_text(encoding="utf-8").split("\n")
    table: dict = {"name": None, "properties": {}, "columns": {}, "measures": {}, "partitions": {}, "problems": []}
    current: dict | None = None
    description: list[str] = []
    i = 0
    while i < len(lines):
        line, text = lines[i], lines[i].strip()
        depth = _depth(line)
        i += 1
        if not text:
            continue
        if depth == 0:
            m = re.fullmatch(rf"table ({NAME})", text)
            if not m or table["name"] is not None:
                table["problems"].append(f"{path.name}: línea inesperada: {text}")
                continue
            table["name"] = unquote(m.group(1))
        elif depth == 1:
            current = None
            if text.startswith("///"):
                description.append(text[3:].strip())
                continue
            if m := re.fullmatch(rf"column ({NAME})", text):
                current = table["columns"].setdefault(unquote(m.group(1)), {"line": i})
            elif m := re.fullmatch(rf"measure ({NAME}) =(.*)", text):
                name, expr = unquote(m.group(1)), m.group(2).strip()
                if not expr:
                    block, i = _block(lines, i, 3)
                    expr = "\n".join(x[3:] if x.startswith("\t\t\t") else x for x in block)
                if name in table["measures"]:
                    table["problems"].append(f"{path.name}: medida repetida: {name}")
                current = table["measures"][name] = {"expression": expr, "line": i, "description_lines": " ".join(description)}
            elif m := re.fullmatch(rf"partition ({NAME}) = (m|calculated)", text):
                current = table["partitions"][unquote(m.group(1))] = {"kind": m.group(2)}
            elif m := re.fullmatch(r"(\w+): (.+)", text):
                table["properties"][m.group(1)] = m.group(2)
            elif not text.startswith(("annotation ", "changedProperty ")):
                table["problems"].append(f"{path.name}:{i}: línea inesperada: {text}")
            description = []
        elif depth == 2 and current is not None:
            if text == "source =" and "kind" in current:
                block, i = _block(lines, i, 4)
                current["source"] = "\n".join(x[4:] for x in block)
            elif m := re.fullmatch(r"source = (.+)", text):
                current["source"] = m.group(1)
            elif m := re.fullmatch(r"(\w+): (.+)", text):
                current[m.group(1)] = m.group(2)
            elif text in FLAGS:
                current[text] = True
            elif not text.startswith(("annotation ", "changedProperty ")):
                table["problems"].append(f"{path.name}:{i}: línea inesperada: {text}")
        else:
            table["problems"].append(f"{path.name}:{i}: sangría inesperada: {text}")
    return table


def read_model(definition: Path) -> dict:
    tables = {}
    problems = []
    for path in sorted((definition / "tables").glob("*.tmdl")):
        problems += layout_problems(path)
        t = read_table(path)
        problems += t.pop("problems")
        if t["name"] is None:
            problems.append(f"{path.name}: no declara ninguna tabla")
            t["name"] = path.stem
        elif t["name"] != path.stem:
            problems.append(f"{path.name}: declara la tabla {t['name']}")
        tables[t["name"]] = t
    for name in ("database.tmdl", "model.tmdl", "expressions.tmdl", "relationships.tmdl"):
        if not (definition / name).is_file():
            problems.append(f"falta {name}")
            continue
        problems += layout_problems(definition / name)

    def text_of(name: str) -> str:
        return (definition / name).read_text(encoding="utf-8") if (definition / name).is_file() else ""

    model_text = text_of("model.tmdl")
    refs = [unquote(x) for x in re.findall(rf"^ref table ({NAME})$", model_text, flags=re.M)]
    relationships = []
    lines = text_of("relationships.tmdl").split("\n")
    for i, line in enumerate(lines):
        if m := re.fullmatch(r"relationship (\S+)", line.strip()):
            props, _ = _block(lines, i + 1, 1)
            rel = {"name": m.group(1)}
            for p in props:
                if pm := re.fullmatch(r"(\w+): (.+)", p.strip()):
                    rel[pm.group(1)] = pm.group(2)
            relationships.append(rel)
    expressions = {}
    text = text_of("expressions.tmdl")
    for m in re.finditer(rf"^expression ({NAME}) = (.+)$", text, flags=re.M):
        expressions[unquote(m.group(1))] = m.group(2)
    return {"tables": tables, "refs": refs, "relationships": relationships, "expressions": expressions,
            "model": model_text, "problems": problems}


# ------------------------------------------------------------------------------------------------ the model
def dax_references(expression: str) -> tuple[set[tuple[str, str]], set[str], set[str]]:
    """(table, column) pairs, bare [names] and bare table names (with the prefixes of this project) of a DAX expression."""
    text = re.sub(r'"(?:[^"]|"")*"', '""', expression)
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"(//|--)[^\n]*", " ", text)
    qualified = {(unquote(t), c) for t, c in re.findall(r"('(?:[^']|'')+'|\b[A-Za-z_][A-Za-z0-9_]*)\[([^\]]+)\]", text)}
    bare = set(re.findall(r"(?<![A-Za-z0-9_'\]])\[([^\]]+)\]", text))
    tables = set(re.findall(r"\b((?:dim|fct|kpi|dq)_[a-z0-9_]+)\b(?!\[)", text))
    return qualified, bare, tables


def model_problems(model: dict, data: bool = True) -> list[str]:
    problems = list(model["problems"])
    tables = model["tables"]
    if sorted(model["refs"]) != sorted(tables):
        problems.append(f"model.tmdl: «ref table» no coincide con la carpeta tables: {sorted(set(model['refs']) ^ set(tables))}")
    tags: dict[str, str] = {}
    measures = {name: t for t in tables.values() for name in t["measures"]}
    for t in tables.values():
        for key in set(t["properties"]) - PROPERTIES["table"]:
            problems.append(f"{t['name']}: propiedad desconocida {key}")
        if t["properties"].get("dataCategory", "Time") != "Time":
            problems.append(f"{t['name']}: dataCategory {t['properties']['dataCategory']} (una tabla de fechas lleva Time)")
        for kind, single in (("columns", "column"), ("measures", "measure"), ("partitions", "partition")):
            for name, obj in t[kind].items():
                for key in set(obj) - PROPERTIES[single] - PARSER_KEYS:
                    problems.append(f"{t['name']}[{name}]: propiedad desconocida {key}")
        for name, c in t["columns"].items():
            if c.get("summarizeBy", "none") not in SUMMARIZE:
                problems.append(f"{t['name']}[{name}]: summarizeBy inválido: {c['summarizeBy']}")
        for name, m in t["measures"].items():
            problems += [f"[{name}]: {p}" for p in dax_shape_problems(m["expression"])]
        for kind in ("columns", "measures"):
            for name, obj in t[kind].items():
                tag = obj.get("lineageTag")
                if not tag:
                    problems.append(f"{t['name']}[{name}]: sin lineageTag")
                elif tag in tags:
                    problems.append(f"{t['name']}[{name}]: lineageTag repetido ({tags[tag]})")
                else:
                    tags[tag] = f"{t['name']}[{name}]"
        for name, c in t["columns"].items():
            inferred = c.get("isNameInferred") and str(c.get("sourceColumn", "")).startswith("[")  # column of a calculated table
            if c.get("dataType") not in DATA_TYPES and not inferred:
                problems.append(f"{t['name']}[{name}]: tipo de dato inválido: {c.get('dataType')}")
            if c.get("sortByColumn"):
                target = unquote(c["sortByColumn"])
                if target not in t["columns"] or target == name:
                    problems.append(f"{t['name']}[{name}]: ordena por una columna que no existe: {target}")
            if name in measures:
                problems.append(f"{t['name']}[{name}]: una medida se llama igual que una columna")
        if not t["partitions"]:
            problems.append(f"{t['name']}: sin partición")
        for name, m in t["measures"].items():
            if not m["expression"].strip():
                problems.append(f"[{name}]: medida vacía")
            qualified, bare, used_tables = dax_references(m["expression"])
            for table, column in qualified:
                if table not in tables:
                    problems.append(f"[{name}]: tabla inexistente {table}")
                elif column not in tables[table]["columns"] and column not in tables[table]["measures"]:
                    problems.append(f"[{name}]: {table}[{column}] no existe")
            for ref in bare:
                if not ref.startswith("@") and ref not in measures:
                    problems.append(f"[{name}]: la medida [{ref}] no existe")
            for table in used_tables - set(tables):
                problems.append(f"[{name}]: tabla inexistente {table}")
    # time intelligence needs a table marked as the date table, with a key column of dates
    if any(TIME_INTELLIGENCE.search(m["expression"]) for t in tables.values() for m in t["measures"].values()):
        marked = [t for t in tables.values() if t["properties"].get("dataCategory") == "Time"
                  and any(c.get("isKey") and c.get("dataType") == "dateTime" for c in t["columns"].values())]
        if len(marked) != 1:
            problems.append("las medidas usan inteligencia de tiempo y no hay una tabla marcada como tabla de fechas "
                            "(dataCategory: Time y una columna de fecha con isKey)")
    # parameter
    folder = model["expressions"].get("CarpetaDatos", "")
    if not re.fullmatch(r'"[^"]+" meta \[IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true\]', folder):
        problems.append(f"expressions.tmdl: el parámetro CarpetaDatos no es un parámetro de texto: {folder[:80]}")
    # relationships
    seen = set()
    for r in model["relationships"]:
        try:
            (ft, fc), (tt, tc) = split_ref(r["fromColumn"]), split_ref(r["toColumn"])
        except (KeyError, ValueError) as e:
            problems.append(f"relación {r['name']}: {e}")
            continue
        if (ft, fc, tt, tc) in seen:
            problems.append(f"relación repetida: {ft}.{fc} -> {tt}.{tc}")
        seen.add((ft, fc, tt, tc))
        ends = [(t, c) for t, c in ((ft, fc), (tt, tc)) if t not in tables or c not in tables[t]["columns"]]
        if ends:
            problems.append(f"relación {ft}.{fc} -> {tt}.{tc}: no existe {ends}")
            continue
        if tables[ft]["columns"][fc].get("dataType") != tables[tt]["columns"][tc].get("dataType"):
            problems.append(f"relación {ft}.{fc} -> {tt}.{tc}: tipos distintos")
    problems += ambiguity_problems(model["relationships"])
    if data:
        problems += data_problems(model)
    return problems


def dax_shape_problems(expression: str) -> list[str]:
    """What a cut or a typo in a measure leaves behind: unbalanced brackets, a VAR without RETURN."""
    text = re.sub(r'"(?:[^"]|"")*"', '""', expression)
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"(//|--)[^\n]*", " ", text)
    text = re.sub(r"'(?:[^']|'')*'", "''", text)
    problems = []
    for opening, closing in ("()", "{}", "[]"):
        depth = 0
        for ch in text:
            depth += (ch == opening) - (ch == closing)
            if depth < 0:
                break
        if depth != 0:
            problems.append(f"«{opening}» y «{closing}» no cuadran")
    if re.search(r"\bVAR\b", text, re.I) and not re.search(r"\bRETURN\b", text, re.I):
        problems.append("tiene VAR y le falta RETURN")
    return problems


def ambiguity_problems(relationships: list[dict]) -> list[str]:
    """Power BI refuses two active filter paths between the same two tables."""
    edges: dict[str, list[str]] = {}
    for r in relationships:
        if r.get("isActive") == "false":
            continue
        try:
            (ft, _), (tt, _) = split_ref(r["fromColumn"]), split_ref(r["toColumn"])
        except (KeyError, ValueError):
            continue
        edges.setdefault(tt, []).append(ft)
        if r.get("crossFilteringBehavior") == "bothDirections":
            edges.setdefault(ft, []).append(tt)
    problems = []

    def walk(node: str, visited: tuple[str, ...], counts: dict[str, int]) -> None:
        for nxt in edges.get(node, []):
            if nxt not in visited:
                counts[nxt] = counts.get(nxt, 0) + 1
                walk(nxt, (*visited, nxt), counts)

    for start in sorted(edges):
        counts: dict[str, int] = {}
        walk(start, (start,), counts)
        problems += [f"relaciones ambiguas: {n} caminos activos de {start} a {end}" for end, n in counts.items() if n > 1]
    return problems


# ------------------------------------------------------------------------------------------------ the data
M_TO_TMDL = {m: t for m, (t, _) in powerbi_pbip.TMDL_TYPES.items()}


@lru_cache(maxsize=None)
def _csv(name: str) -> pd.DataFrame:
    """The CSV as Power Query reads it: every value as text, an empty field as an empty text (not as a missing value)."""
    return pd.read_csv(paths.EXPORTS / f"{name}.csv", dtype=str, keep_default_na=False)


def m_types(source: str) -> list[tuple[str, str]]:
    return re.findall(r'\{"([^"]+)", ((?:type \w+)|(?:\w+\.Type))\}', source)


def bad_values(values: pd.Series, m_type: str) -> pd.Series:
    """The values Power Query (culture en-US) could not convert to the type, or would change on the way."""
    v = values[values != ""]
    if m_type == "Int64.Type":
        return v[~v.str.fullmatch(r"-?\d+(\.0+)?")]
    if m_type in ("type number", "Currency.Type"):
        return v[~v.str.fullmatch(r"-?\d+(\.\d+)?([eE][-+]?\d+)?")]
    if m_type == "type logical":
        return v[~v.isin(["true", "false", "True", "False", "TRUE", "FALSE"])]
    if m_type == "type date":
        return v[pd.to_datetime(v, format="%Y-%m-%d", errors="coerce").isna()]
    if m_type == "type datetime":
        return v[pd.to_datetime(v, format="%Y-%m-%d %H:%M:%S", errors="coerce").isna()]
    return v.iloc[0:0]


def data_problems(model: dict) -> list[str]:
    problems = []
    tables = model["tables"]
    for name, t in tables.items():
        partition = next(iter(t["partitions"].values()), {})
        if partition.get("kind") != "m":
            continue  # a calculated table (the measure table) reads no file
        source = partition.get("source", "")
        if f'CarpetaDatos & "\\{name}.csv"' not in source:
            problems.append(f"{name}: su consulta no lee {name}.csv de la carpeta CarpetaDatos")
            continue
        declared = m_types(source)
        columns = list(t["columns"])
        if [c for c, _ in declared] != columns:
            problems.append(f"{name}: las columnas de la consulta M no son las del modelo")
        for c, m_type in declared:
            if c in t["columns"] and M_TO_TMDL.get(m_type) != t["columns"][c].get("dataType"):
                problems.append(f"{name}[{c}]: {m_type} en M y {t['columns'][c].get('dataType')} en el modelo")
        if not (paths.EXPORTS / f"{name}.csv").exists():
            problems.append(f"{name}.csv no existe")
            continue
        df = _csv(name)
        if list(df.columns) != columns:
            problems.append(f"{name}.csv: las columnas no son las del modelo")
            continue
        for c, m_type in declared:
            bad = bad_values(df[c], m_type)
            if len(bad):
                problems.append(f"{name}[{c}]: {len(bad)} valores no convierten a {m_type}, por ejemplo {bad.iloc[0]!r}")
        for c, props in t["columns"].items():
            if props.get("sortByColumn") and unquote(props["sortByColumn"]) in df.columns:
                by = unquote(props["sortByColumn"])
                if (df.groupby(c)[by].nunique() > 1).any():
                    problems.append(f"{name}[{c}]: tiene más de un valor de {by} y no puede ordenarse por esa columna")
        if t["properties"].get("dataCategory") == "Time":
            key = next((c for c, p in t["columns"].items() if p.get("isKey")), None)
            if key is None:
                problems.append(f"{name}: tabla de fechas sin columna clave (isKey)")
            else:
                days = pd.to_datetime(df[key], format="%Y-%m-%d", errors="coerce")
                full = pd.date_range(days.min(), days.max(), freq="D")
                if days.isna().any() or not days.is_unique or len(days) != len(full):
                    problems.append(f"{name}[{key}]: la tabla de fechas debe tener un día por fila, sin huecos ni repetidos")
    for r in model["relationships"]:
        try:
            (ft, fc), (tt, tc) = split_ref(r["fromColumn"]), split_ref(r["toColumn"])
        except (KeyError, ValueError):
            continue
        if (ft not in tables or tt not in tables or fc not in tables[ft]["columns"] or tc not in tables[tt]["columns"]
                or not (paths.EXPORTS / f"{ft}.csv").exists() or not (paths.EXPORTS / f"{tt}.csv").exists()):
            continue
        keys, values = _csv(tt)[tc], _csv(ft)[fc]
        if (keys == "").any() or not keys.is_unique:
            problems.append(f"{tt}[{tc}]: la llave del lado uno tiene vacíos o repetidos")
        orphans = set(values[values != ""]) - set(keys)
        if orphans:
            problems.append(f"{ft}[{fc}]: {len(orphans)} valores sin pareja en {tt}, por ejemplo {sorted(orphans)[0]!r}")
        if tables[tt]["columns"][tc].get("dataType") == "dateTime":
            types = {c: m for c, m in m_types(next(iter(tables[ft]["partitions"].values())).get("source", ""))}
            if types.get(fc) != "type date":
                problems.append(f"{ft}[{fc}]: une con una fecha y debe ser de tipo fecha, no fecha y hora")
    return problems


# ------------------------------------------------------------------------------------------------ the JSON files
def _registry():
    from referencing import Registry, Resource
    from referencing.jsonschema import DRAFT7

    def retrieve(uri: str) -> Resource:
        if not uri.startswith(SCHEMA_PREFIX):
            raise LookupError(uri)
        path = SCHEMAS / uri[len(SCHEMA_PREFIX):]
        return Resource.from_contents(json.loads(path.read_text(encoding="utf-8")), default_specification=DRAFT7)

    return Registry(retrieve=retrieve)


def json_files(root: Path) -> list[Path]:
    """The JSON files this project writes: the .pbip, the item files and the definition of the report. Not the themes
    (they have no schema) nor what Power BI Desktop adds for itself (.pbi folders, diagramLayout.json)."""
    report, model = root / f"{powerbi_pbip.NAME}.Report", root / f"{powerbi_pbip.NAME}.SemanticModel"
    files = [root / f"{powerbi_pbip.NAME}.pbip", report / "definition.pbir", report / ".platform",
             model / "definition.pbism", model / ".platform"]
    files += sorted((report / "definition").rglob("*.json")) if (report / "definition").exists() else []
    return [p for p in files if p.exists() or p.name != ".platform"]


def schema_problems(root: Path) -> list[str]:
    try:
        import jsonschema
    except ImportError:
        return ["no se validó contra los esquemas: falta jsonschema (pip install -r requirements-dev.txt)"]
    registry = _registry()
    validators: dict[str, object] = {}
    problems = []
    for path in json_files(root):
        rel = path.relative_to(root).as_posix()
        if not path.is_file():
            problems.append(f"falta {rel}")
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            problems.append(f"{rel}: JSON inválido: {e}")
            continue
        uri = doc.get("$schema")
        if not uri:
            problems.append(f"{rel}: sin $schema")
            continue
        if uri not in validators:
            try:
                schema = registry.get_or_retrieve(uri).value.contents
            except Exception:  # noqa: BLE001 - any failure to find the schema is reported the same way
                problems.append(f"{rel}: no hay copia del esquema {uri}")
                continue
            validators[uri] = jsonschema.Draft7Validator(schema, registry=registry)
        for e in validators[uri].iter_errors(doc):
            problems.append(f"{rel}: {e.json_path}: {e.message[:160]}")
    return problems


# ------------------------------------------------------------------------------------------------ the report
def field_refs(node, aliases: dict | None = None):
    """(kind, table, name) of every column and measure a piece of the report refers to."""
    if isinstance(node, dict):
        if isinstance(node.get("From"), list):
            aliases = {**(aliases or {}), **{f["Name"]: f["Entity"] for f in node["From"] if "Entity" in f}}
        for kind in ("Column", "Measure"):
            inner = node.get(kind)
            if isinstance(inner, dict) and "Property" in inner:
                source = inner.get("Expression", {}).get("SourceRef", {})
                yield kind, source.get("Entity") or (aliases or {}).get(source.get("Source")), inner["Property"]
        for value in node.values():
            yield from field_refs(value, aliases)
    elif isinstance(node, list):
        for value in node:
            yield from field_refs(value, aliases)


def read_json(path: Path) -> dict:
    """A JSON file of the project; a missing or broken one is a problem worth naming, not a traceback."""
    if not path.is_file():
        raise ProjectError(f"falta {path.name}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ProjectError(f"{path.name}: JSON inválido ({e})") from e
    if not isinstance(doc, dict):
        raise ProjectError(f"{path.name}: no es un objeto JSON")
    return doc


class ProjectError(Exception):
    """A part of the project is missing or unreadable: the checks of that part cannot run."""


def report_problems(root: Path, model: dict, data: bool = True) -> list[str]:
    problems = []
    tables = model["tables"]
    pbip = root / f"{powerbi_pbip.NAME}.pbip"
    artifacts = read_json(pbip).get("artifacts") or [{}]
    report_path = artifacts[0].get("report", {}).get("path")
    if not report_path:
        raise ProjectError(f"{pbip.name}: no dice dónde está el informe (artifacts[0].report.path)")
    report_dir = root / report_path
    pbir = read_json(report_dir / "definition.pbir")
    by_path = pbir.get("datasetReference", {}).get("byPath", {}).get("path")
    if not by_path:
        raise ProjectError("definition.pbir: el informe debe apuntar al modelo de la carpeta (datasetReference.byPath)")
    model_dir = (report_dir / by_path).resolve()
    if not (model_dir / "definition.pbism").exists():
        problems.append(f"definition.pbir apunta a {model_dir.name}, que no es un modelo semántico")
    for folder, kind in ((report_dir, "Report"), (model_dir, "SemanticModel")):
        platform = read_json(folder / ".platform") if (folder / ".platform").exists() else {}
        if platform.get("metadata", {}).get("type") != kind:
            problems.append(f"{folder.name}/.platform: el tipo debe ser {kind}")
    definition = report_dir / "definition"
    report = read_json(definition / "report.json")
    for package in report.get("resourcePackages", []):
        for item in package.get("items", []):
            if not (report_dir / "StaticResources" / package["type"] / item["path"]).exists():
                problems.append(f"report.json: falta el recurso {package['type']}/{item['path']}")
            elif item["type"] in ("CustomTheme", "BaseTheme"):
                theme = read_json(report_dir / "StaticResources" / package["type"] / item["path"])
                if "name" not in theme:
                    problems.append(f"el tema {item['path']} no tiene nombre")
    pages = read_json(definition / "pages" / "pages.json")
    folders = {p.name for p in (definition / "pages").iterdir() if p.is_dir()}
    if not isinstance(pages.get("pageOrder"), list):
        raise ProjectError("pages.json: falta pageOrder")
    if set(pages["pageOrder"]) != folders or len(set(pages["pageOrder"])) != len(pages["pageOrder"]):
        problems.append("pages.json: pageOrder no coincide con las carpetas de páginas")
    if pages.get("activePageName") not in pages["pageOrder"]:
        problems.append("pages.json: activePageName no es una de las páginas")
    names = set()
    for folder in sorted(folders):
        try:
            page = read_json(definition / "pages" / folder / "page.json")
            page["width"], page["height"], page["displayName"] = int(page["width"]), int(page["height"]), str(page["displayName"])
        except (ProjectError, KeyError, TypeError, ValueError) as e:
            problems.append(f"página {folder}: no se pudo revisar ({e})")
            continue
        if page.get("name") != folder:
            problems.append(f"página {folder}: el nombre no es el de su carpeta")
        boxes = []
        for vpath in sorted((definition / "pages" / folder / "visuals").glob("*/visual.json")):
            where = f"{page['displayName']} / {vpath.parent.name}"
            try:
                problems += visual_problems(vpath, page, tables, names, boxes, where, data)
            except (ProjectError, KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
                problems.append(f"{where}: no se pudo revisar ({type(e).__name__}: {e})")
        for (a, pa), (b, pb) in combinations(boxes, 2):
            if (pa["x"] < pb["x"] + pb["width"] and pb["x"] < pa["x"] + pa["width"]
                    and pa["y"] < pb["y"] + pb["height"] and pb["y"] < pa["y"] + pa["height"]):
                problems.append(f"{a} y {b} se superponen")
    return problems


def visual_problems(vpath: Path, page: dict, tables: dict, names: set, boxes: list, where: str, data: bool) -> list[str]:
    problems = []
    v = read_json(vpath)
    title = v.get("visual", {}).get("visualContainerObjects", {}).get("title", [{}])[0].get("properties", {}).get("text")
    label = title["expr"]["Literal"]["Value"].strip("'") if title else v.get("visual", {}).get("visualType", "?")
    where = f"{where} ({label})"
    if v["name"] != vpath.parent.name or v["name"] in names:
        problems.append(f"{where}: nombre repetido o distinto del de su carpeta")
    names.add(v["name"])
    pos = v["position"]
    if pos["x"] < 0 or pos["y"] < 0 or pos["x"] + pos["width"] > page["width"] or pos["y"] + pos["height"] > page["height"]:
        problems.append(f"{where}: se sale de la página")
    boxes.append((where, pos))
    visual = v.get("visual", {})
    roles = visual.get("query", {}).get("queryState", {})
    allowed = ROLES.get(visual.get("visualType"))
    if allowed is None:
        problems.append(f"{where}: tipo de visual sin revisar: {visual.get('visualType')}")
    elif set(roles) - allowed:
        problems.append(f"{where}: roles que no son de {visual['visualType']}: {sorted(set(roles) - allowed)}")
    needed = REQUIRED_ROLES.get(visual.get("visualType"), set())
    empty = sorted(r for r in needed if not roles.get(r, {}).get("projections"))
    if empty:
        problems.append(f"{where}: le faltan campos en {empty}")
    if visual.get("visualType") in ("card", "slicer") and len(roles.get("Values", {}).get("projections", [])) > 1:
        problems.append(f"{where}: una tarjeta o un segmentador llevan un solo campo")
    for kind, known in (("objects", OBJECTS), ("visualContainerObjects", CONTAINER_OBJECTS)):
        for name in sorted(set(visual.get(kind, {})) - known):
            problems.append(f"{where}: objeto de formato desconocido {name}")
    refs = []
    for items in roles.values():
        refs += [p["queryRef"] for p in items.get("projections", [])]
    if len(refs) != len(set(refs)):
        problems.append(f"{where}: campos repetidos")
    fields = [json.dumps(p["field"], sort_keys=True) for items in roles.values() for p in items.get("projections", [])]
    for s in visual.get("query", {}).get("sortDefinition", {}).get("sort", []):
        if json.dumps(s["field"], sort_keys=True) not in fields:
            problems.append(f"{where}: ordena por un campo que no está en el visual")
    for kind, table, name in field_refs(v):
        if table not in tables:
            problems.append(f"{where}: tabla inexistente {table}")
        elif kind == "Column" and name not in tables[table]["columns"]:
            problems.append(f"{where}: columna inexistente {table}[{name}]")
        elif kind == "Measure" and name not in tables[table]["measures"]:
            problems.append(f"{where}: medida inexistente [{name}]")
    if data:
        for f in v.get("filterConfig", {}).get("filters", []):
            problems += [f"{where}: {p}" for p in filter_value_problems(f)]
    return problems


def filter_value_problems(f: dict) -> list[str]:
    """The values of a basic filter must exist in the data: a value that does not filters nothing."""
    problems = []
    column = f["field"]["Column"]
    table, name = column["Expression"]["SourceRef"]["Entity"], column["Property"]
    present = set(_csv(table)[name])
    for value in re.findall(r"'((?:[^']|'')*)'", json.dumps(f["filter"]["Where"], ensure_ascii=False)):
        if value.replace("''", "'") not in present:
            problems.append(f"el filtro usa {value!r}, que no está en {table}[{name}]")
    return problems


# ------------------------------------------------------------------------------------------------ all of it
def check(root: Path | None = None, data: bool = True) -> list[str]:
    """Every problem found, in words. An empty list means the project passed every check."""
    root = root or powerbi_pbip.OUT
    problems: list[str] = []

    def run(what: str, step):
        try:
            return step()
        except ProjectError as e:
            problems.append(f"{what}: {e}")
        except (OSError, UnicodeDecodeError, KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            problems.append(f"{what}: no se pudo revisar ({type(e).__name__}: {e})")
        return None

    problems += run("esquemas", lambda: schema_problems(root)) or []
    model = run("modelo", lambda: read_model(root / f"{powerbi_pbip.NAME}.SemanticModel" / "definition"))
    if model is None:
        return problems
    problems += run("modelo", lambda: model_problems(model, data=data)) or []
    problems += run("informe", lambda: report_problems(root, model, data=data)) or []
    return problems


def summary(root: Path | None = None) -> dict:
    """What the project contains: to print it and to quote it in the guide."""
    root = root or powerbi_pbip.OUT
    model = read_model(root / f"{powerbi_pbip.NAME}.SemanticModel" / "definition")
    report = root / f"{powerbi_pbip.NAME}.Report" / "definition" / "pages"
    return {
        "tables": len(model["tables"]),
        "data_tables": sum(any(x.get("kind") == "m" for x in t["partitions"].values()) for t in model["tables"].values()),
        "relationships": len(model["relationships"]),
        "measures": sum(len(t["measures"]) for t in model["tables"].values()),
        "pages": len([p for p in report.iterdir() if p.is_dir()]),
        "visuals": len(list(report.glob("*/visuals/*/visual.json"))),
    }
