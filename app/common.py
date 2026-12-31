"""Shared helpers of the Streamlit app: data loading, filters, number formats and chart style.

The app reads only the CSV files of exports/powerbi (the same files Power BI uses), so it runs
anywhere without a database.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

EXPORTS = ROOT / "exports" / "powerbi"
BLUE, ORANGE, GREEN, GRAY, GRAY_L, INK = "#2a78d6", "#eb6834", "#17966a", "#9aa5b1", "#d9dee4", "#1f2933"
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
DATE_COLUMNS = {"date_day", "month_start", "week_start", "install_date", "retire_date", "executed_date", "scheduled_date", "first_date", "last_date"}
TIME_COLUMNS = {"created_at", "reported_at", "started_at", "finished_at", "ended_at"}


def setup_page(title: str, icon: str) -> None:
    st.set_page_config(page_title=title, page_icon=icon, layout="wide")
    st.title(title)


@st.cache_data(show_spinner=False)
def load(name: str) -> pd.DataFrame:
    df = pd.read_csv(EXPORTS / f"{name}.csv")
    for col in df.columns:
        if col in DATE_COLUMNS or col in TIME_COLUMNS:
            df[col] = pd.to_datetime(df[col])
    return df


def num(x, d: int = 0) -> str:
    """Spanish number format: 1.234,5"""
    if x is None or pd.isna(x):
        return "–"
    return f"{x:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def mcop(x, d: int = 0) -> str:
    return f"{num(x / 1e6, d)} M COP"


def millions(x, d: int = 0) -> str:
    """Value in millions without the unit, for metric cards whose label already says 'M COP'."""
    return num(x / 1e6, d)


def fmt(d: int = 0, sign: bool = False):
    """Formatter for tables: Spanish separators, an optional leading sign and a dash for missing values."""
    def _format(v):
        if v is None or pd.isna(v):
            return "–"
        text = num(abs(v) if sign else v, d)
        return (("+" if v > 0 else "−" if v < 0 else "") + text) if sign else text
    return _format


def month_axis(fig, months, every: int = 6, **where) -> None:
    """Month ticks with Spanish labels (plotly writes month names in English)."""
    months = pd.DatetimeIndex(sorted(pd.to_datetime(pd.Series(list(months)).dropna().unique())))
    if len(months) == 0:
        return
    ticks = [m for m in pd.date_range(months.min().to_period("M").to_timestamp(), months.max(), freq="MS") if (m.month - 1) % every == 0]
    fig.update_xaxes(tickvals=ticks, ticktext=[f"{MONTHS[m.month - 1]} {m.year}" for m in ticks], **where)


def pct(x, d: int = 1) -> str:
    return f"{num(x, d)} %"


def sidebar_filters() -> dict:
    """Year, area and criticality filters shared by every page. Returns the selection and the machines it covers."""
    assets = load("dim_asset")
    known = assets[assets.asset_id != "DESCONOCIDO"]
    st.sidebar.header("Filtros")
    years = st.sidebar.multiselect("Año", [2024, 2025, 2026], default=[2024, 2025, 2026], key="f_years")
    areas = st.sidebar.multiselect("Área", sorted(known.area_name_es.unique()), key="f_areas", placeholder="Todas")
    crit = st.sidebar.multiselect("Criticidad", ["A", "B", "C", "ND"], key="f_crit", placeholder="Todas")
    sel = known
    if areas:
        sel = sel[sel.area_name_es.isin(areas)]
    if crit:
        sel = sel[sel.criticality.isin(crit)]
    everything = not areas and not crit
    ids = set(sel.asset_id) | ({"DESCONOCIDO"} if everything else set())
    st.sidebar.caption(f"{len(sel)} máquinas seleccionadas")
    st.sidebar.divider()
    st.sidebar.caption("Planta ficticia con datos simulados. Código, consultas SQL y documentación en el repositorio.")
    return {"years": years or [2024, 2025, 2026], "asset_ids": ids, "assets": sel, "everything": everything}


def by_selection(df: pd.DataFrame, sel: dict, date_col: str) -> pd.DataFrame:
    out = df[df.asset_id.isin(sel["asset_ids"])] if "asset_id" in df.columns else df
    return out[out[date_col].dt.year.isin(sel["years"])]


def plant_kpis(km: pd.DataFrame) -> dict:
    """Indicators of a slice of kpi_asset_month, always as a ratio of sums."""
    t = km[["scheduled_hours", "operating_hours", "unplanned_down_hours", "planned_down_hours", "failures", "failure_repair_hours",
            "failures_with_repair_time", "maintenance_cost", "downtime_cost", "labour_hours", "reactive_labour_hours"]].sum()
    return {
        "availability": 100 * t.operating_hours / t.scheduled_hours if t.scheduled_hours else float("nan"),
        "mtbf": t.operating_hours / t.failures if t.failures else float("nan"),
        "mttr": t.failure_repair_hours / t.failures_with_repair_time if t.failures_with_repair_time else float("nan"),
        "failures": t.failures, "unplanned_hours": t.unplanned_down_hours, "planned_hours": t.planned_down_hours,
        "maintenance_cost": t.maintenance_cost, "downtime_cost": t.downtime_cost,
        "reactive_pct": 100 * t.reactive_labour_hours / t.labour_hours if t.labour_hours else float("nan"),
        "operating_hours": t.operating_hours,
    }


def style(fig, height: int = 380, legend_top: bool = True):
    """Same look for every chart: quiet grid, Spanish separators, legend above the plot."""
    fig.update_layout(
        height=height, margin={"l": 10, "r": 10, "t": 40 if legend_top else 20, "b": 10}, separators=",.",
        font={"family": "Inter, system-ui, sans-serif", "size": 13, "color": INK}, plot_bgcolor="white", paper_bgcolor="rgba(0,0,0,0)",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0, "title": None},
        hoverlabel={"bgcolor": "white", "font_size": 13},
    )
    fig.update_xaxes(showgrid=False, linecolor=GRAY_L, ticks="")
    fig.update_yaxes(gridcolor="#eef0f2", linecolor="rgba(0,0,0,0)", zeroline=False, ticks="")
    return fig


def note(text: str) -> None:
    st.caption(text)
