"""Exports the star schema to CSV: the single source for Power BI and for the Streamlit app."""

from __future__ import annotations

import pandas as pd

from . import paths, warehouse

TABLES = [
    "dim_asset", "dim_date", "dim_shift", "dim_component", "dim_failure_mode", "dim_order_type", "dim_technician",
    "dim_part", "dim_pm_plan", "fct_work_orders", "fct_asset_shift", "fct_parts_usage", "fct_production_stops",
    "fct_pm_compliance", "kpi_asset_month", "kpi_asset_component", "kpi_pm_compliance_month", "kpi_backlog_week",
    "dq_rule_results", "dq_kpi_impact",
]
SORT = {
    "fct_work_orders": ["order_number"], "fct_asset_shift": ["asset_id", "date_day", "shift_id"],
    "fct_parts_usage": ["date_day", "usage_id"], "fct_production_stops": ["stop_id"], "fct_pm_compliance": ["order_number"],
    "kpi_asset_month": ["asset_id", "month_start"], "kpi_asset_component": ["asset_id", "component_id"],
    "kpi_pm_compliance_month": ["area_id", "plan_code", "month_start"], "kpi_backlog_week": ["week_start", "work_group"],
    "dq_rule_results": ["rule_id"], "dq_kpi_impact": ["sort_order"], "dim_date": ["date_day"], "dim_asset": ["asset_id"],
}


MONEY_COLUMNS = {"downtime_cost_per_hour", "unit_cost", "unit_cost_2024"}


def logical_types(name: str, target: str = "duckdb") -> dict[str, str]:
    """Type of every column as the model declares it: text, integer, decimal, money, boolean, date or datetime.

    It is read from the warehouse catalogue, so the files say the same on DuckDB and on PostgreSQL even when
    pandas would guess differently (an integer column with empty cells, for example).
    """
    cols = warehouse.query(
        f"select column_name, lower(data_type) as data_type from information_schema.columns "
        f"where table_schema = 'marts' and table_name = '{name}' order by ordinal_position", target)
    out = {}
    for column, dtype in zip(cols.column_name, cols.data_type, strict=True):
        if dtype in ("integer", "bigint", "smallint", "hugeint"):
            kind = "integer"
        elif dtype.startswith(("decimal", "numeric", "double", "real", "float")):
            kind = "money" if column.endswith("_cost") or column in MONEY_COLUMNS else "decimal"
        elif dtype == "boolean":
            kind = "boolean"
        elif dtype == "date":
            kind = "date"
        elif dtype.startswith("timestamp"):
            kind = "datetime"
        else:
            kind = "text"
        out[column] = kind
    return out


def tidy(df: pd.DataFrame, types: dict[str, str]) -> pd.DataFrame:
    """ISO dates, lower-case booleans, whole numbers without decimals and at most six decimals elsewhere,
    so every tool reads the files the same way."""
    out = df.copy()
    for col in out.columns:
        s, kind = out[col], types.get(col, "text")
        if kind == "integer":
            out[col] = pd.to_numeric(s).round().astype("Int64")
        elif kind == "date":
            out[col] = pd.to_datetime(s).dt.strftime("%Y-%m-%d")
        elif kind == "datetime":
            out[col] = pd.to_datetime(s).dt.strftime("%Y-%m-%d %H:%M:%S")
        elif kind == "boolean":
            out[col] = s.map({True: "true", False: "false"})
        elif kind in ("decimal", "money"):
            out[col] = pd.to_numeric(s).astype(float).round(6)
    return out


def export_all(out_dir=paths.EXPORTS, target: str = "duckdb") -> dict[str, int]:
    import json

    out_dir.mkdir(parents=True, exist_ok=True)
    counts, schema = {}, {}
    for name in TABLES:
        df = warehouse.table(name, target=target)
        if name in SORT:
            df = df.sort_values(SORT[name], kind="stable")
        schema[name] = logical_types(name, target)
        tidy(df, schema[name]).to_csv(out_dir / f"{name}.csv", index=False, lineterminator="\n")
        counts[name] = len(df)
    (out_dir / "schema.json").write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8", newline="\n")
    return counts
