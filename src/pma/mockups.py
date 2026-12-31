"""Mock-ups of the three Power BI report pages, drawn with the real numbers of the exports.

A .pbix file cannot be built on Linux, so the Power BI kit ships what is needed to build the report in
Power BI Desktop: data, model, measures, theme and these pages as the target. When the report is built,
its cards must show the numbers of these images (they come from the same CSV files).
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import FancyBboxPatch

from . import paths
from .plots import BLUE, BLUE_L, GRAY, GREEN, GRID, INK, INK2, MONTHS, MUTED, ORANGE, num, px, rbar

W, H = 1280, 720
PAGE, CARD, LINE = "#f3f4f6", "#ffffff", "#e1e4e8"


def read(name: str) -> pd.DataFrame:
    return pd.read_csv(paths.EXPORTS / f"{name}.csv")


class Page:
    def __init__(self, title: str, subtitle: str, slicers: list[str]):
        self.fig = plt.figure(figsize=(W / 100, H / 100), dpi=200, facecolor=PAGE)
        self.bg = self.fig.add_axes([0, 0, 1, 1])
        self.bg.set_xlim(0, W)
        self.bg.set_ylim(H, 0)
        self.bg.axis("off")
        self.bg.text(28, 40, title, fontsize=px(22), fontweight="bold", color=INK, va="baseline")
        self.bg.text(28, 62, subtitle, fontsize=px(12.5), color=INK2, va="baseline")
        x = W - 28
        for label in reversed(slicers):
            w = 26 + 6.9 * len(label)
            self.box(x - w, 22, w, 30, radius=15)
            self.bg.text(x - w / 2, 37.5, label, fontsize=px(12), color=INK2, ha="center", va="center")
            x -= w + 10

    def box(self, x, y, w, h, radius=8):
        self.bg.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}", fc=CARD, ec=LINE, lw=px(1.2)))

    def card(self, x, y, w, label: str, value: str, note: str = "", h=84):
        self.box(x, y, w, h)
        self.bg.text(x + 16, y + 26, label, fontsize=px(12), color=INK2, va="baseline")
        self.bg.text(x + 16, y + 58, value, fontsize=px(24), fontweight="bold", color=INK, va="baseline")
        if note:
            self.bg.text(x + 16, y + 75, note, fontsize=px(10.5), color=MUTED, va="baseline")

    def cards(self, items, y=84):
        n, gap = len(items), 14
        w = (W - 56 - gap * (n - 1)) / n
        for i, item in enumerate(items):
            self.card(28 + i * (w + gap), y, w, *item)

    def panel(self, x, y, w, h, title: str, left=52, right=18, top=44, bottom=34):
        """White visual with a title; returns the axes for its plot area."""
        self.box(x, y, w, h)
        self.bg.text(x + 16, y + 26, title, fontsize=px(13.5), fontweight="bold", color=INK, va="baseline")
        ax = self.fig.add_axes([(x + left) / W, 1 - (y + h - bottom) / H, (w - left - right) / W, (h - top - bottom) / H])
        ax.set_facecolor(CARD)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.tick_params(labelsize=px(11), colors=INK2, length=0, pad=px(5))
        for spine in ax.spines.values():
            spine.set_color(LINE)
        return ax

    def table(self, x, y, w, h, title: str, columns: list[str], rows: list[list[str]], widths: list[float], align: str):
        self.box(x, y, w, h)
        self.bg.text(x + 16, y + 26, title, fontsize=px(13.5), fontweight="bold", color=INK, va="baseline")
        usable, x0, y0 = w - 32, x + 16, y + 52
        edges = [x0 + usable * sum(widths[:i]) for i in range(len(widths) + 1)]
        row_h = min(25, (h - 66) / max(len(rows), 1))
        for j, col in enumerate(columns):
            xa = edges[j] if align[j] == "l" else edges[j + 1]
            self.bg.text(xa, y0, col, fontsize=px(11), color=MUTED, ha="left" if align[j] == "l" else "right", va="baseline")
        self.bg.plot([x0, x0 + usable], [y0 + 8, y0 + 8], color=LINE, lw=px(1.2))
        for i, row in enumerate(rows):
            yy = y0 + 8 + row_h * (i + 0.68)
            for j, cell in enumerate(row):
                xa = edges[j] if align[j] == "l" else edges[j + 1]
                self.bg.text(xa, yy, cell, fontsize=px(11.5), color=INK, ha="left" if align[j] == "l" else "right", va="baseline")

    def save(self, name: str, out_dir=None):
        out_dir = out_dir or paths.ROOT / "powerbi" / "mockups"
        out_dir.mkdir(parents=True, exist_ok=True)
        self.bg.text(28, H - 12, "Maqueta de la página de Power BI · datos simulados de una planta ficticia", fontsize=px(10), color=MUTED)
        path = out_dir / f"{name}.png"
        self.fig.savefig(path, dpi=200, facecolor=PAGE)
        plt.close(self.fig)
        return path


def month_axis(ax, months, every=6):
    months = pd.to_datetime(pd.Series(list(months)))
    ticks = [m for m in months if m.month % every == 1]
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{MONTHS[m.month - 1]} {str(m.year)[2:]}" for m in ticks])


def hbars(page: Page, ax, labels, values, colours, fmt, thick=15):
    n = len(values)
    ax.set_xlim(0, max(values) * 1.22)
    ax.set_ylim(-0.6, n - 0.4)
    ax.set_yticks(range(n))
    ax.set_yticklabels(labels)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    ax.spines["left"].set_visible(False)
    page.fig.canvas.draw()
    for i, v in enumerate(values):
        rbar(ax, i, 0, v, thick, colours[i] if isinstance(colours, list) else colours, horizontal=True, r=3)
        ax.text(v + max(values) * 0.02, i, fmt(v), va="center", fontsize=px(11), color=INK2)


# ---------------------------------------------------------------------------------------------- page 1
def page_reliability(out_dir=None):
    km, assets, comp = read("kpi_asset_month"), read("dim_asset"), read("dim_component")
    kac, pm = read("kpi_asset_component"), read("fct_pm_compliance")
    km["month_start"] = pd.to_datetime(km["month_start"])
    tot = km[["scheduled_hours", "operating_hours", "unplanned_down_hours", "failures", "failure_repair_hours", "failures_with_repair_time"]].sum()
    done = pm[pm.outcome != "PENDIENTE"]
    page = Page("Confiabilidad de la planta", "Autopartes del Altiplano (planta ficticia) · enero de 2024 a octubre de 2026",
                ["Año: todos", "Área: todas", "Criticidad: todas"])
    page.cards([
        ("Disponibilidad", f"{num(100 * tot.operating_hours / tot.scheduled_hours, 1)} %", "del tiempo programado"),
        ("MTBF", f"{num(tot.operating_hours / tot.failures)} h", "horas de operación entre fallas"),
        ("MTTR", f"{num(tot.failure_repair_hours / tot.failures_with_repair_time, 1)} h", "duración media de la reparación"),
        ("Fallas", num(tot.failures), "con paro de máquina"),
        ("Paro no programado", f"{num(tot.unplanned_down_hours)} h", "dentro del tiempo programado"),
        ("Cumplimiento del preventivo", f"{num(100 * (done.outcome == 'A_TIEMPO').mean(), 1)} %", "trabajos hechos a tiempo"),
    ])
    m = km.groupby("month_start")[["operating_hours", "failures"]].sum()
    roll = m.rolling(3, min_periods=1).sum()
    ax = page.panel(28, 184, 604, 250, "MTBF, promedio móvil de 3 meses (h)")
    ax.plot(roll.index, roll.operating_hours / roll.failures, color=BLUE, lw=px(2.5))
    ax.yaxis.grid(True, color=GRID, lw=px(1))
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    month_axis(ax, roll.index)

    by_area = km.merge(assets[["asset_id", "area_name_es"]], on="asset_id")
    by_area = by_area[by_area.asset_id != "DESCONOCIDO"].groupby("area_name_es")[["operating_hours", "scheduled_hours"]].sum()
    avail = (100 * by_area.operating_hours / by_area.scheduled_hours).sort_values()
    ax = page.panel(648, 184, 604, 250, "Tiempo perdido por mantenimiento, por área (% del tiempo programado)", left=150)
    lost = (100 - avail).sort_values()
    hbars(page, ax, list(lost.index), list(lost.values), [ORANGE if v == lost.max() else BLUE for v in lost.values], lambda v: f"{num(v, 2)} %")

    by_sys = kac.merge(comp[["component_id", "system_name_es", "system_id"]], on="component_id")
    by_sys = by_sys[~by_sys.system_id.isin(["ND", "NA"])].groupby("system_name_es").failures.sum().sort_values()
    ax = page.panel(28, 450, 440, 238, "Fallas por sistema", left=168)
    hbars(page, ax, list(by_sys.index), list(by_sys.values), BLUE, lambda v: num(v))

    by_cls = km.merge(assets[["asset_id", "class_name_es"]], on="asset_id")
    by_cls = by_cls[by_cls.asset_id != "DESCONOCIDO"].groupby("class_name_es")[
        ["failures", "operating_hours", "scheduled_hours", "failure_repair_hours", "failures_with_repair_time"]].sum()
    by_cls = by_cls.sort_values("failures", ascending=False).head(7)
    rows = [[k, num(r.failures), num(r.operating_hours / r.failures), num(r.failure_repair_hours / r.failures_with_repair_time, 1),
             f"{num(100 * r.operating_hours / r.scheduled_hours, 1)} %"] for k, r in by_cls.iterrows()]
    page.table(484, 450, 768, 238, "Indicadores por clase de máquina", ["Clase", "Fallas", "MTBF (h)", "MTTR (h)", "Disponibilidad"], rows,
               [0.44, 0.12, 0.14, 0.14, 0.16], "lrrrr")
    return page.save("pagina_1_confiabilidad", out_dir)


# ---------------------------------------------------------------------------------------------- page 2
def page_costs(out_dir=None):
    km, comp, kac = read("kpi_asset_month"), read("dim_component"), read("kpi_asset_component")
    km["month_start"] = pd.to_datetime(km["month_start"])
    tot = km[["maintenance_cost", "downtime_cost", "labour_cost", "parts_cost", "external_cost", "labour_hours", "reactive_labour_hours", "operating_hours"]].sum()
    page = Page("Costos y malos actores", "Costo de mantenimiento y producción perdida por paros no programados · millones de COP",
                ["Año: todos", "Área: todas", "Clase: todas"])
    page.cards([
        ("Costo total de las fallas", f"{num((tot.maintenance_cost + tot.downtime_cost) / 1e6)} M", "mantenimiento + producción perdida"),
        ("Costo de mantenimiento", f"{num(tot.maintenance_cost / 1e6)} M", "mano de obra, repuestos y servicios"),
        ("Producción perdida", f"{num(tot.downtime_cost / 1e6)} M", "horas de paro x costo por hora"),
        ("Trabajo reactivo", f"{num(100 * tot.reactive_labour_hours / tot.labour_hours)} %", "de las horas hombre"),
        ("Mantenimiento por hora operada", f"{num(tot.maintenance_cost / tot.operating_hours)} COP", "costo / horas de operación"),
    ])
    by_asset = km[km.asset_id != "DESCONOCIDO"].groupby("asset_id")[["maintenance_cost", "downtime_cost", "failures", "unplanned_down_hours"]].sum()
    by_asset["total"] = by_asset.maintenance_cost + by_asset.downtime_cost
    top = by_asset.sort_values("total", ascending=False)
    share = 100 * top.total.cumsum() / top.total.sum()
    t10 = top.head(10).iloc[::-1]
    ax = page.panel(28, 184, 604, 280, "Pareto del costo por máquina: las 10 primeras (millones de COP)", left=64)
    hbars(page, ax, list(t10.index), list(t10.total / 1e6), BLUE, lambda v: num(v), thick=14)
    for i, a in enumerate(t10.index):
        ax.text(ax.get_xlim()[1], i, f"{num(share[a])} % acum.", va="center", ha="right", fontsize=px(10.5), color=MUTED)

    m = km.groupby("month_start")[["parts_cost", "labour_cost", "external_cost"]].sum() / 1e6
    ax = page.panel(648, 184, 604, 280, "Costo de mantenimiento por mes (millones de COP)", top=62)
    width = 20
    bottom = pd.Series(0.0, index=m.index)
    for col, colour in (("parts_cost", BLUE), ("labour_cost", ORANGE), ("external_cost", GREEN)):
        ax.bar(m.index, m[col] - 1.2, bottom=bottom + 1.2, width=width, color=colour, lw=0)
        bottom += m[col]
    ax.yaxis.grid(True, color=GRID, lw=px(1))
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    month_axis(ax, m.index)
    for k, (label, colour) in enumerate((("Repuestos", BLUE), ("Mano de obra", ORANGE), ("Servicios externos", GREEN))):
        page.bg.text(664 + k * 130, 232, "■", color=colour, fontsize=px(12), va="baseline")
        page.bg.text(678 + k * 130, 232, label, fontsize=px(11), color=INK2, va="baseline")

    ax = page.panel(28, 480, 440, 208, "Fallas y horas de paro por máquina", bottom=40, left=58)
    known = by_asset
    ax.scatter(known.failures, known.unplanned_down_hours, s=px(34), color=BLUE_L, edgecolor=CARD, lw=px(0.8), zorder=3)
    worst = known.sort_values("total", ascending=False).head(4)
    ax.scatter(worst.failures, worst.unplanned_down_hours, s=px(46), color=ORANGE, edgecolor=CARD, lw=px(0.8), zorder=4)
    for a, r in worst.iterrows():
        ax.annotate(a, (r.failures, r.unplanned_down_hours), xytext=(5, 3), textcoords="offset points", fontsize=px(10.5), color=INK)
    ax.margins(x=0.1, y=0.14)
    ax.set_xlabel("Fallas", fontsize=px(11), color=INK2, labelpad=px(2))
    ax.set_ylabel("Horas de paro", fontsize=px(11), color=INK2)
    ax.grid(True, color=GRID, lw=px(1))
    ax.set_axisbelow(True)

    pairs = kac[kac.asset_id != "DESCONOCIDO"].merge(comp[["component_id", "component_name_es"]], on="component_id")
    pairs = pairs[pairs.component_id != "SIN_CLASIFICAR"].sort_values("total_cost", ascending=False).head(6)
    rows = [[r.asset_id, r.component_name_es[:34], num(r.failures), num(r.unplanned_downtime_hours), num(r.total_cost / 1e6)]
            for r in pairs.itertuples()]
    page.table(484, 480, 768, 208, "Combinaciones de máquina y componente más costosas", ["Máquina", "Componente", "Fallas", "Horas de paro", "Costo (M COP)"],
               rows, [0.12, 0.43, 0.12, 0.16, 0.17], "llrrr")
    return page.save("pagina_2_costos", out_dir)


# ---------------------------------------------------------------------------------------------- page 3
def page_pm_and_quality(out_dir=None):
    pm, back = read("kpi_pm_compliance_month"), read("kpi_backlog_week")
    rules, val, wo = read("dq_rule_results"), read("dq_validation"), read("fct_work_orders")
    pm["month_start"] = pd.to_datetime(pm["month_start"])
    back["week_start"] = pd.to_datetime(back["week_start"])
    due = pm.jobs_due.sum() - pm.jobs_pending.sum()
    open_orders = wo[wo.status.isin(["ABIERTA", "EN_ESPERA_REPUESTO"])]
    as_of = pd.to_datetime(wo.created_at).max()
    age = (as_of - pd.to_datetime(open_orders.scheduled_date).fillna(pd.to_datetime(open_orders.created_at))).dt.days
    fixable = rules[~rules.rule_id.isin(["R19", "R21"])]
    page = Page("Preventivo, pendientes y calidad de los datos", "Cumplimiento del plan preventivo, trabajo pendiente y lo que el modelo reparó en los archivos",
                ["Año: todos", "Área: todas", "Plan: todos"])
    page.cards([
        ("Cumplimiento del preventivo", f"{num(100 * pm.jobs_on_time.sum() / due, 1)} %", "trabajos hechos a tiempo"),
        ("Preventivos omitidos", num(pm.jobs_skipped.sum()), f"{num(100 * pm.jobs_skipped.sum() / due, 1)} % de los programados"),
        ("Órdenes abiertas", num(len(open_orders)), "a la fecha del reporte"),
        ("Abiertas hace más de 90 días", num(int((age > 90).sum())), "probablemente hechas y sin cerrar"),
        ("Problemas de datos reparados", f"{num(100 * fixable.rows_fixed.sum() / fixable.rows_affected.sum())} %", f"{num(fixable.rows_affected.sum())} filas afectadas"),
    ])
    months = pm.groupby("month_start")[["jobs_on_time", "jobs_due", "jobs_pending"]].sum()
    plant = 100 * months.jobs_on_time / (months.jobs_due - months.jobs_pending)
    iny = pm[pm.area_id == "INY"].groupby("month_start")[["jobs_on_time", "jobs_due", "jobs_pending"]].sum()
    iny = 100 * iny.jobs_on_time / (iny.jobs_due - iny.jobs_pending)
    ax = page.panel(28, 184, 604, 250, "Cumplimiento del preventivo por mes (%)", right=92)
    ax.plot(plant.index, plant.values, color=GRAY, lw=px(2.2))
    ax.plot(iny.index, iny.values, color=BLUE, lw=px(2.5))
    ax.text(plant.index[-1] + pd.Timedelta(days=12), plant.values[-1] + 4, "Planta", fontsize=px(11), color=INK2, va="center")
    ax.text(iny.index[-1] + pd.Timedelta(days=12), iny.values[-1] - 5, "Inyección", fontsize=px(11), color=BLUE, va="center", fontweight="bold")
    ax.set_ylim(0, 105)
    ax.yaxis.grid(True, color=GRID, lw=px(1))
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    month_axis(ax, plant.index)

    ax = page.panel(648, 184, 604, 250, "Trabajo pendiente al final de cada semana (órdenes)", right=118)
    for group, colour, label in (("REACTIVO", ORANGE, "Correctivo"), ("PROACTIVO", BLUE, "Preventivo vencido"), ("MEJORA", GRAY, "Mejoras")):
        s = back[back.work_group == group].set_index("week_start").open_orders
        ax.plot(s.index, s.values, color=colour, lw=px(2.2))
        ax.text(s.index[-1] + pd.Timedelta(days=12), s.values[-1], label, fontsize=px(11), color=INK2, va="center")
    ax.yaxis.grid(True, color=GRID, lw=px(1))
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    month_axis(ax, pd.date_range(back.week_start.min(), back.week_start.max(), freq="MS"))

    v = val.set_index("metric_id")
    names = {"mttr_hours": ("MTTR (h)", 1), "unplanned_downtime_hours": ("Paro no programado (h)", 0), "mtbf_hours": ("MTBF (h)", 0),
             "availability": ("Disponibilidad (%)", 1), "failures": ("Fallas", 0), "maintenance_cost": ("Costo de mantenimiento (M COP)", 0)}
    rows = []
    for key, (label, dec) in names.items():
        scale = 1e6 if key == "maintenance_cost" else 1
        rows.append([label, num(v.loc[key, "naive_value"] / scale, dec), num(v.loc[key, "clean_value"] / scale, dec),
                     f"{num(v.loc[key, 'naive_error_pct'])} %"])
    page.table(28, 450, 520, 238, "Indicadores sin limpiar y con el modelo limpio", ["Indicador", "Sin limpiar", "Limpio", "Error sin limpiar"], rows,
               [0.46, 0.18, 0.16, 0.20], "lrrr")

    top = fixable[fixable.rows_affected > 0].sort_values("rows_affected", ascending=False).head(7).iloc[::-1]
    ax = page.panel(564, 450, 688, 238, "Problemas de datos más frecuentes (filas afectadas)", left=318)
    hbars(page, ax, [f"{r.rule_id} · {r.rule_name}"[:48] for r in top.itertuples()], list(top.rows_affected),
          [ORANGE if r.rows_unresolved == r.rows_affected else BLUE for r in top.itertuples()], lambda x: num(x), thick=13)
    return page.save("pagina_3_preventivo_y_calidad", out_dir)


def make_all(out_dir=None) -> list:
    return [page_reliability(out_dir), page_costs(out_dir), page_pm_and_quality(out_dir)]

