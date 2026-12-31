"""Static figures for the README, the report and the Power BI mock-ups.

Every analytical chart is drawn from the result of a query in sql/analysis (the SQL is the single source
of the numbers). Sizes are given in screen pixels; images are saved at twice that size.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import font_manager as fm  # noqa: E402
from matplotlib.patches import PathPatch  # noqa: E402
from matplotlib.path import Path as MplPath  # noqa: E402
from matplotlib.transforms import IdentityTransform  # noqa: E402

from . import paths  # noqa: E402

# The typeface ships with the repository (assets/fonts, SIL Open Font License) so the charts look the same on
# Windows, Linux and CI. The bundled files go first in matplotlib's list: they win over any installed copy.
for _f in sorted(paths.FONTS.glob("Inter-*.otf")):
    fm.fontManager.addfont(str(_f))
    fm.fontManager.ttflist.insert(0, fm.fontManager.ttflist.pop())

INK, INK2, MUTED = "#1f2933", "#52606d", "#7b8794"
GRID, AXIS, SURFACE = "#e4e7eb", "#cbd2d9", "#ffffff"
BLUE, ORANGE, GREEN = "#2a78d6", "#eb6834", "#17966a"      # validated with the dataviz palette checker on white
BLUE_L, ORANGE_L, GRAY, GRAY_L = "#a9c9ef", "#f6c3ac", "#9aa5b1", "#d9dee4"
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def px(n: float) -> float:
    """Screen pixels to points (figures are W/100 x H/100 inches at 200 dpi)."""
    return n * 0.72


plt.rcParams.update({
    "font.family": ["Inter", "DejaVu Sans"], "font.size": px(15), "text.color": INK,
    "axes.labelcolor": INK2, "axes.edgecolor": AXIS, "axes.linewidth": px(1.5), "axes.facecolor": SURFACE,
    "figure.facecolor": SURFACE, "savefig.facecolor": SURFACE, "xtick.color": INK2, "ytick.color": INK2,
    "xtick.labelsize": px(14), "ytick.labelsize": px(14), "xtick.major.size": 0, "ytick.major.size": 0,
    "xtick.major.pad": px(8), "ytick.major.pad": px(8), "axes.grid": False, "grid.color": GRID,
    "grid.linewidth": px(1.5), "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "legend.fontsize": px(14), "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round",
    "text.hinting": "no_hinting",          # set here so the text is drawn the same whatever the machine's matplotlibrc says
})


def num(x: float, d: int = 0) -> str:
    """Spanish number format: 1.234,5"""
    return f"{x:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".").replace("-", "−")


def new_fig(w: int, h: int):
    return plt.figure(figsize=(w / 100, h / 100), dpi=200)


def header(fig, title: str, subtitle: str = "", x: float = 0.045):
    """Title 46 px below the top edge and subtitle 36 px below it, whatever the height of the figure."""
    h = fig.get_figheight() * 100
    fig.text(x, 1 - 46 / h, title, fontsize=px(21), fontweight="bold", color=INK, va="baseline")
    if subtitle:
        fig.text(x, 1 - 82 / h, subtitle, fontsize=px(14.5), color=INK2, va="baseline")


def legend(fig, items, x: float, y_px: float):
    """Colour keys in one row; `items` = [(colour, label)], y_px = pixels below the top edge."""
    h, w = fig.get_figheight() * 100, fig.get_figwidth() * 100
    for colour, label in items:
        fig.text(x, 1 - y_px / h, "■", color=colour, fontsize=px(15), va="baseline")
        fig.text(x + 17 / w, 1 - y_px / h, label, fontsize=px(14), color=INK2, va="baseline")
        x += (17 + 8.3 * len(label) + 34) / w


def footer(fig, text: str = "Datos simulados de una planta ficticia · plant-maintenance-analytics"):
    fig.text(0.045, 0.028, text, fontsize=px(11.5), color=MUTED, va="baseline")


def ygrid(ax):
    ax.yaxis.grid(True)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)


def xgrid(ax):
    ax.xaxis.grid(True)
    ax.set_axisbelow(True)
    ax.spines["bottom"].set_visible(False)


def rbar(ax, pos, v0, v1, thick, color, r=4, horizontal=False, zorder=3):
    """Bar with a rounded data end and a square baseline. `thick` and `r` in screen pixels.
    Call it after the limits and the position of the axes are final (it draws in image coordinates)."""
    t, rr = thick * 2.0, r * 2.0
    if horizontal:
        (a0, c), (a1, _) = ax.transData.transform([(v0, pos), (v1, pos)])
    else:
        (c, a0), (_, a1) = ax.transData.transform([(pos, v0), (pos, v1)])
    s = 1 if a1 >= a0 else -1
    rr = min(rr, abs(a1 - a0), t / 2)
    lo, hi, e = c - t / 2, c + t / 2, a1 - s * rr
    pts = [(a0, lo), (e, lo), (a1, lo), (a1, lo + rr), (a1, hi - rr), (a1, hi), (e, hi), (a0, hi), (a0, lo)]
    codes = [MplPath.MOVETO, MplPath.LINETO, MplPath.CURVE3, MplPath.CURVE3, MplPath.LINETO, MplPath.CURVE3,
             MplPath.CURVE3, MplPath.LINETO, MplPath.CLOSEPOLY]
    if not horizontal:
        pts = [(q, p) for p, q in pts]
    patch = PathPatch(MplPath(pts, codes), fc=color, ec="none", transform=IdentityTransform(), zorder=zorder)
    patch.set_clip_on(False)
    ax.add_artist(patch)


def month_ticks(ax, months: pd.Series, every: int = 3):
    months = pd.to_datetime(months)
    idx = [i for i, m in enumerate(months) if m.month % every == 1]
    ax.set_xticks([months.iloc[i] for i in idx])
    ax.set_xticklabels([f"{MONTHS[months.iloc[i].month - 1]}\n{months.iloc[i].year}" if months.iloc[i].month == 1
                        else MONTHS[months.iloc[i].month - 1] for i in idx])


def save(fig, name: str, out_dir=None):
    out_dir = out_dir or paths.FIGURES
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{name}.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


# ------------------------------------------------------------------------------------------ analytical figures
def kpi_trend(q01: pd.DataFrame, out_dir=None):
    d = q01.copy()
    d["month_start"] = pd.to_datetime(d["month_start"])
    fig = new_fig(1100, 620)
    mtbf = (d.mtbf_hours * d.failures).sum() / d.failures.sum()
    header(fig, f"En promedio, una máquina falla cada {num(mtbf)} horas de operación",
           f"MTBF de la planta, promedio móvil de 3 meses, y disponibilidad mensual · {d.month_start.dt.year.min()}–{d.month_start.dt.year.max()}")
    top = fig.add_axes([0.075, 0.49, 0.895, 0.31])
    bot = fig.add_axes([0.075, 0.14, 0.895, 0.25])
    top.plot(d.month_start, d.mtbf_3m_hours, color=BLUE, lw=px(3))
    top.set_ylim(d.mtbf_3m_hours.min() * 0.78, d.mtbf_3m_hours.max() * 1.08)
    ygrid(top)
    top.set_ylabel("MTBF (h)")
    last = d.iloc[-1]
    top.annotate(f"{num(last.mtbf_3m_hours)} h", (last.month_start, last.mtbf_3m_hours), xytext=(8, 0), textcoords="offset points",
                 va="center", fontsize=px(14), color=INK, fontweight="bold", annotation_clip=False)
    low = d.loc[d.mtbf_3m_hours.idxmin()]
    top.plot([low.month_start], [low.mtbf_3m_hours], "o", ms=px(9), color=ORANGE, mec=SURFACE, mew=px(2), zorder=5)
    top.annotate(f"Mínimo: {num(low.mtbf_3m_hours)} h\n({MONTHS[low.month_start.month - 1]} {low.month_start.year})",
                 (low.month_start, low.mtbf_3m_hours), xytext=(0, -14), textcoords="offset points", ha="center", va="top",
                 fontsize=px(13), color=INK2)
    top.set_xticklabels([])
    month_ticks(top, d.month_start)
    top.set_xticklabels([])
    bot.plot(d.month_start, d.availability_pct, color=GREEN, lw=px(3))
    bot.set_ylim(min(95.5, d.availability_pct.min() - 0.3), 99.2)
    ygrid(bot)
    bot.set_ylabel("Disponibilidad (%)")
    month_ticks(bot, d.month_start)
    for ax in (top, bot):
        ax.set_xlim(d.month_start.min() - pd.Timedelta(days=15), d.month_start.max() + pd.Timedelta(days=75))
    footer(fig)
    return save(fig, "01_tendencia_kpi", out_dir)


def pareto(q02: pd.DataFrame, out_dir=None):
    d = q02.head(15).iloc[::-1].reset_index(drop=True)
    fig = new_fig(1100, 700)
    header(fig, f"Quince máquinas concentran el {num(q02.head(15).cumulative_pct.iloc[-1])} % del costo de las fallas",
           "Costo de mantenimiento más producción perdida por paros no programados, millones de COP, todo el periodo")
    ax = fig.add_axes([0.26, 0.1, 0.62, 0.72])
    total = d.maintenance_cost_mcop + d.downtime_cost_mcop
    ax.set_xlim(0, total.max() * 1.02)
    ax.set_ylim(-0.6, len(d) - 0.4)
    ax.set_yticks(range(len(d)))
    ax.set_yticklabels([f"{a}  ·  {n.rsplit(' ', 1)[0]}" for a, n in zip(d.asset_id, d.asset_name, strict=True)])
    xgrid(ax)
    ax.spines["left"].set_visible(False)
    ax.xaxis.set_major_formatter(lambda v, _: num(v))
    for i, row in d.iterrows():
        ax.barh(i, row.downtime_cost_mcop, height=0.62, color=BLUE, zorder=3)
        gap = total.max() * 0.004
        rbar(ax, i, row.downtime_cost_mcop + gap, row.downtime_cost_mcop + gap + row.maintenance_cost_mcop, 0.62 * 31, ORANGE, horizontal=True)
        ax.text(total[i] + total.max() * 0.012, i, f"{num(row.cumulative_pct)} %", va="center", fontsize=px(13.5), color=INK2)
    ax.text(total.max() * 1.012, len(d) - 0.1, "Acumulado", fontsize=px(12.5), color=MUTED, va="bottom")
    legend(fig, [(BLUE, "Producción perdida"), (ORANGE, "Mantenimiento (mano de obra, repuestos y servicios)")], 0.26, 116)
    footer(fig)
    return save(fig, "02_pareto_maquinas", out_dir)


def pm_vs_failures(q05: pd.DataFrame, out_dir=None):
    d = q05.copy()
    d["month_start"] = pd.to_datetime(d["month_start"])
    drop = d[d.pm_compliance_pct < 60]
    fig = new_fig(1100, 660)
    header(fig, "Cuando se deja de hacer el preventivo, las fallas llegan después",
           "Área de inyección · cumplimiento del preventivo mensual y trimestral, y fallas por cada 1.000 horas de operación")
    top = fig.add_axes([0.075, 0.5, 0.9, 0.28])
    bot = fig.add_axes([0.075, 0.12, 0.9, 0.28])
    for ax in (top, bot):
        ax.set_xlim(d.month_start.min() - pd.Timedelta(days=15), d.month_start.max() + pd.Timedelta(days=95))
        if len(drop):
            ax.axvspan(drop.month_start.min() - pd.Timedelta(days=15), drop.month_start.max() + pd.Timedelta(days=15), color=ORANGE_L, alpha=0.35, lw=0)
        ygrid(ax)
    top.plot(d.month_start, d.pm_compliance_pct, color=BLUE, lw=px(3))
    top.set_ylim(0, 108)
    top.set_ylabel("Cumplimiento (%)")
    month_ticks(top, d.month_start)
    top.set_xticklabels([])
    if len(drop):
        top.text(drop.month_start.min() + (drop.month_start.max() - drop.month_start.min()) / 2, 112,
                 f"{len(drop)} meses por debajo del 60 %", ha="center", va="bottom", fontsize=px(13), color=INK2, clip_on=False)
    bot.plot(d.month_start, d.failures_per_1000h, color=ORANGE, lw=px(3))
    base = d[d.month_start < drop.month_start.min()].failures_per_1000h.mean() if len(drop) else d.failures_per_1000h.mean()
    bot.plot([d.month_start.min(), d.month_start.max()], [base, base], color=GRAY, lw=px(1.5), ls=(0, (4, 3)))
    bot.text(d.month_start.max() + pd.Timedelta(days=22), base, f"Promedio\nantes: {num(base, 1)}", va="center", fontsize=px(12.5), color=MUTED)
    peak = d.loc[d.failures_per_1000h.idxmax()]
    bot.plot([peak.month_start], [peak.failures_per_1000h], "o", ms=px(9), color=ORANGE, mec=SURFACE, mew=px(2), zorder=5)
    bot.annotate(f"{num(peak.failures_per_1000h, 1)}", (peak.month_start, peak.failures_per_1000h), xytext=(8, 4), textcoords="offset points",
                 fontsize=px(14), fontweight="bold", color=INK)
    bot.set_ylim(0, d.failures_per_1000h.max() * 1.2)
    bot.set_ylabel("Fallas / 1.000 h")
    month_ticks(bot, d.month_start)
    footer(fig)
    return save(fig, "05_preventivo_vs_fallas", out_dir)


def naive_vs_clean(plant: pd.DataFrame, out_dir=None):
    p = plant.set_index("metric_id")
    items = [("mttr_hours", "MTTR", "horas", 1), ("unplanned_downtime_hours", "Paro no programado", "miles de horas", 0),
             ("mtbf_hours", "MTBF", "horas", 1), ("availability", "Disponibilidad", "%", 1)]
    fig = new_fig(1100, 600)
    ratio = p.loc["mttr_hours", "naive_value"] / p.loc["mttr_hours", "true_value"]
    header(fig, f"Los mismos datos, dos respuestas: sin limpiar, el MTTR se multiplica por {num(ratio)}",
           "Indicadores de la planta calculados con los archivos tal como llegan, con el modelo limpio y con la verdad del simulador")
    for k, (mid, name, unit, dec) in enumerate(items):
        ax = fig.add_axes([0.06 + k * 0.237, 0.2, 0.19, 0.5])
        scale = 1000.0 if mid == "unplanned_downtime_hours" else 1.0
        vals = [p.loc[mid, "naive_value"] / scale, p.loc[mid, "clean_value"] / scale, p.loc[mid, "true_value"] / scale]
        dec_k = 1 if mid == "unplanned_downtime_hours" else dec
        ax.set_xlim(-0.6, 2.6)
        ax.set_ylim(0, max(vals) * 1.18)
        ax.set_xticks([0, 1, 2])
        ax.set_xticklabels(["Sin\nlimpiar", "Limpio", "Verdad"])
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        fig.canvas.draw()
        for i, (v, c) in enumerate(zip(vals, [ORANGE, BLUE, GRAY], strict=True)):
            rbar(ax, i, 0, v, 46, c)
            ax.text(i, v + max(vals) * 0.025, num(v, dec_k), ha="center", va="bottom", fontsize=px(14.5), fontweight="bold", color=INK)
        ax.set_title(f"{name}\n", fontsize=px(16), fontweight="bold", loc="left", pad=px(2))
        ax.text(0, 1.02, unit, transform=ax.transAxes, fontsize=px(12.5), color=MUTED)
    footer(fig, "Sin limpiar: copias contadas dos veces, fechas con el año mal digitado, paros medidos por reloj · Datos simulados")
    return save(fig, "15_sin_limpiar_vs_limpio", out_dir)


def shift_response(q04: pd.DataFrame, out_dir=None):
    d = q04.reset_index(drop=True)
    fig = new_fig(1100, 560)
    night = d[d.shift_name == "Noche"].iloc[0]
    day = d[d.shift_name == "Mañana"].iloc[0]
    header(fig, f"De noche la respuesta a una falla tarda {num(100 * (night.median_response_min / day.median_response_min - 1))} % más",
           "Fallas con paro de máquina · mediana por turno (la media engaña: unas pocas reparaciones muy largas la inflan)")
    specs = [("median_response_min", "Tiempo de respuesta", "minutos desde el reporte hasta que llega el técnico", 0),
             ("median_repair_hours", "Tiempo de reparación", "horas desde el inicio hasta el fin del trabajo", 2)]
    for k, (col, name, unit, dec) in enumerate(specs):
        ax = fig.add_axes([0.07 + k * 0.48, 0.17, 0.4, 0.5])
        ax.set_xlim(-0.6, 2.6)
        ax.set_ylim(0, d[col].max() * 1.2)
        ax.set_xticks(range(3))
        ax.set_xticklabels(d.shift_name)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        fig.canvas.draw()
        for i, v in enumerate(d[col]):
            rbar(ax, i, 0, v, 64, ORANGE if d.shift_name[i] == "Noche" else BLUE)
            ax.text(i, v + d[col].max() * 0.03, num(v, dec), ha="center", va="bottom", fontsize=px(16), fontweight="bold")
        ax.set_title(f"{name}\n", fontsize=px(16.5), fontweight="bold", loc="left", pad=px(2))
        ax.text(0, 1.03, unit, transform=ax.transAxes, fontsize=px(12.5), color=MUTED)
    footer(fig)
    return save(fig, "04_respuesta_por_turno", out_dir)


def before_after(q07: pd.DataFrame, out_dir=None):
    d = q07.copy()
    fig = new_fig(1100, 560)
    m = d[d.machine_group == "PH-07"].set_index("period").failures_per_1000h
    before, after = m.iloc[0], m.iloc[1]
    header(fig, f"El rediseño de sellos bajó las fallas hidráulicas de la PH-07 un {num(100 * (1 - after / before))} %",
           "Fallas hidráulicas por cada 1.000 horas de operación, antes y después del 15 de marzo de 2026")
    ax = fig.add_axes([0.07, 0.17, 0.88, 0.55])
    groups = ["PH-07", "Otras prensas hidráulicas"]
    ax.set_xlim(-0.7, 1.7)
    ax.set_ylim(0, d.failures_per_1000h.max() * 1.22)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["PH-07 (con el rediseño)", "Las otras nueve prensas (sin cambios)"])
    ygrid(ax)
    fig.canvas.draw()
    for gi, g in enumerate(groups):
        sub = d[d.machine_group == g].sort_values("period")
        for pi, (_, row) in enumerate(sub.iterrows()):
            x = gi + (-0.17 if pi == 0 else 0.17)
            rbar(ax, x, 0, row.failures_per_1000h, 92, GRAY if pi == 0 else (ORANGE if gi == 0 else BLUE))
            ax.text(x, row.failures_per_1000h + d.failures_per_1000h.max() * 0.03, num(row.failures_per_1000h, 2), ha="center", va="bottom",
                    fontsize=px(16), fontweight="bold")
            ax.text(x, -d.failures_per_1000h.max() * 0.0, "", ha="center")
            ax.text(x, d.failures_per_1000h.max() * 0.04, "Antes" if pi == 0 else "Después", ha="center", va="bottom", fontsize=px(12.5),
                    color=SURFACE if row.failures_per_1000h > d.failures_per_1000h.max() * 0.2 else INK2, zorder=6)
    footer(fig, "El grupo de control no mejora: la baja es del rediseño, no de un periodo más tranquilo · Datos simulados")
    return save(fig, "07_antes_y_despues", out_dir)


def repeat_failures(q08: pd.DataFrame, out_dir=None):
    d = q08.head(10).iloc[::-1].reset_index(drop=True)
    top = q08.iloc[0]
    fig = new_fig(1100, 600)
    header(fig, f"El {num(top.repeat_pct)} % de las fallas de mangueras y racores se repite antes de una semana",
           "Fallas que repiten el mismo componente en la misma máquina dentro de los 7 días siguientes a la reparación, % del total")
    ax = fig.add_axes([0.3, 0.1, 0.62, 0.7])
    ax.set_xlim(0, d.repeat_pct.max() * 1.15)
    ax.set_ylim(-0.6, len(d) - 0.4)
    ax.set_yticks(range(len(d)))
    ax.set_yticklabels(d.component)
    xgrid(ax)
    ax.spines["left"].set_visible(False)
    ax.xaxis.set_major_formatter(lambda v, _: f"{num(v)} %")
    fig.canvas.draw()
    for i, row in d.iterrows():
        rbar(ax, i, 0, row.repeat_pct, 26, ORANGE if row.component == top.component else BLUE, horizontal=True)
        ax.text(row.repeat_pct + d.repeat_pct.max() * 0.012, i, f"{num(row.repeat_pct, 1)} %   ({int(row.repeat_failures)} de {int(row.failures)})",
                va="center", fontsize=px(13.5), color=INK2)
    footer(fig)
    return save(fig, "08_fallas_repetidas", out_dir)


def dq_rules(q14: pd.DataFrame, out_dir=None):
    d = q14[q14.rows_affected > 0].copy()
    d = d[~d.rule_id.isin(["R19", "R21"])].sort_values("affected_pct").reset_index(drop=True)
    fig = new_fig(1100, 760)
    header(fig, "Qué traían mal los archivos y cuánto se pudo reparar",
           "Filas afectadas como % de las filas revisadas por cada regla; a la derecha, cuántas son")
    ax = fig.add_axes([0.37, 0.1, 0.5, 0.71])
    ax.set_xlim(0, d.affected_pct.max() * 1.05)
    ax.set_ylim(-0.6, len(d) - 0.4)
    ax.set_yticks(range(len(d)))
    ax.set_yticklabels([f"{r} · {n}" for r, n in zip(d.rule_id, d.rule_name, strict=True)], fontsize=px(13))
    xgrid(ax)
    ax.spines["left"].set_visible(False)
    ax.xaxis.set_major_formatter(lambda v, _: f"{num(v)} %")
    fig.canvas.draw()
    for i, row in d.iterrows():
        fixed_pct = row.affected_pct * row.rows_fixed / row.rows_affected
        if fixed_pct > 0:
            rbar(ax, i, 0, fixed_pct, 20, BLUE, horizontal=True, r=4 if row.rows_unresolved == 0 else 0)
        if row.rows_unresolved > 0:
            rbar(ax, i, fixed_pct + (d.affected_pct.max() * 0.004 if fixed_pct > 0 else 0), row.affected_pct + d.affected_pct.max() * 0.004, 20, ORANGE, horizontal=True)
        ax.text(row.affected_pct + d.affected_pct.max() * 0.02, i, num(row.rows_affected), va="center", fontsize=px(13), color=INK2)
    legend(fig, [(BLUE, "Reparadas por el modelo"), (ORANGE, "Sin resolver (necesitan a una persona)")], 0.37, 124)
    footer(fig)
    return save(fig, "14_reglas_de_calidad", out_dir)


def waiting_for_parts(q06: pd.DataFrame, out_dir=None):
    d = q06.copy()
    d["month_start"] = pd.to_datetime(d["month_start"])
    peak = d.loc[d.waits_over_8h_3m_pct.idxmax()]
    fig = new_fig(1100, 560)
    header(fig, f"A mediados de 2025, {num(peak.waits_over_8h_3m_pct)} de cada 100 reparaciones hidráulicas esperaron más de 8 horas",
           "Reparaciones hidráulicas con más de 8 horas de espera (tiempo de reloj menos tiempo de trabajo), % · promedio móvil de 3 meses")
    ax = fig.add_axes([0.075, 0.15, 0.895, 0.6])
    ax.plot(d.month_start, d.waits_over_8h_3m_pct, color=BLUE, lw=px(3))
    ax.plot([peak.month_start], [peak.waits_over_8h_3m_pct], "o", ms=px(9), color=ORANGE, mec=SURFACE, mew=px(2), zorder=5)
    ax.annotate(f"{num(peak.waits_over_8h_3m_pct)} %\n{MONTHS[peak.month_start.month - 1]} {peak.month_start.year}", (peak.month_start, peak.waits_over_8h_3m_pct),
                xytext=(10, 0), textcoords="offset points", va="center", fontsize=px(14), fontweight="bold")
    ax.set_ylim(0, d.waits_over_8h_3m_pct.max() * 1.2)
    ax.set_xlim(d.month_start.min() - pd.Timedelta(days=15), d.month_start.max() + pd.Timedelta(days=15))
    ax.yaxis.set_major_formatter(lambda v, _: f"{num(v)} %")
    ygrid(ax)
    month_ticks(ax, d.month_start)
    footer(fig, "El CMMS no registra la espera: se deduce de las horas hombre · Datos simulados de una planta ficticia")
    return save(fig, "06_espera_por_repuestos", out_dir)


def lost_time(q17: pd.DataFrame, out_dir=None):
    d = q17.iloc[::-1].reset_index(drop=True)
    maint = q17[q17.cause_group == "MANTENIMIENTO"].share_of_hours_pct.sum()
    fig = new_fig(1100, 580)
    header(fig, f"Mantenimiento explica el {num(maint)} % del tiempo perdido que registra producción",
           "Horas de paro por causa según la bitácora de producción, todo el periodo")
    ax = fig.add_axes([0.24, 0.1, 0.68, 0.7])
    ax.set_xlim(0, d.stop_hours.max() * 1.14)
    ax.set_ylim(-0.6, len(d) - 0.4)
    ax.set_yticks(range(len(d)))
    ax.set_yticklabels(d.cause_name)
    xgrid(ax)
    ax.spines["left"].set_visible(False)
    ax.xaxis.set_major_formatter(lambda v, _: num(v))
    fig.canvas.draw()
    for i, row in d.iterrows():
        rbar(ax, i, 0, row.stop_hours, 26, BLUE if row.cause_group == "MANTENIMIENTO" else GRAY, horizontal=True)
        ax.text(row.stop_hours + d.stop_hours.max() * 0.012, i, f"{num(row.stop_hours)} h · {num(row.share_of_hours_pct, 1)} %", va="center",
                fontsize=px(13.5), color=INK2)
    legend(fig, [(BLUE, "Mantenimiento"), (GRAY, "Operación y otros")], 0.24, 112)
    footer(fig)
    return save(fig, "17_tiempo_perdido_por_causa", out_dir)


def trade_coverage(q18: pd.DataFrame, out_dir=None):
    d = q18.copy()
    ins = d[d.trade == "Instrumentación"].set_index("shift_name").mean_hours_lost
    fig = new_fig(1100, 560)
    header(fig, f"Una falla de instrumentación pierde {num(100 * (ins['Tarde'] / ins['Mañana'] - 1))} % más horas en la tarde que en la mañana",
           "Horas de producción perdidas por falla, promedio por especialidad del componente y por turno")
    top = d.mean_hours_lost.max() * 1.2
    for k, trade in enumerate(["Mecánica", "Eléctrica", "Instrumentación"]):
        sub = d[d.trade == trade].reset_index(drop=True)
        ax = fig.add_axes([0.06 + k * 0.32, 0.17, 0.26, 0.5])
        ax.set_xlim(-0.6, 2.6)
        ax.set_ylim(0, top)
        ax.set_xticks(range(3))
        ax.set_xticklabels(sub.shift_name)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        fig.canvas.draw()
        for i, row in sub.iterrows():
            highlight = trade == "Instrumentación" and row.shift_name != "Mañana"
            rbar(ax, i, 0, row.mean_hours_lost, 58, ORANGE if highlight else BLUE)
            ax.text(i, row.mean_hours_lost + top * 0.025, num(row.mean_hours_lost, 1), ha="center", va="bottom", fontsize=px(16), fontweight="bold")
        ax.set_title(f"{trade}\n", fontsize=px(16.5), fontweight="bold", loc="left", pad=px(2))
        ax.text(0, 1.03, f"{num(sub.failures.sum())} fallas", transform=ax.transAxes, fontsize=px(12.5), color=MUTED)
    footer(fig, "Los instrumentistas trabajan en la mañana, de lunes a viernes · Datos simulados de una planta ficticia")
    return save(fig, "18_cobertura_por_especialidad", out_dir)


def make_all(results: dict[str, pd.DataFrame], plant: pd.DataFrame, out_dir=None) -> list:
    """`results` maps the two-digit number of each query to its result."""
    return [
        kpi_trend(results["01"], out_dir), pareto(results["02"], out_dir), shift_response(results["04"], out_dir),
        pm_vs_failures(results["05"], out_dir), waiting_for_parts(results["06"], out_dir), before_after(results["07"], out_dir),
        repeat_failures(results["08"], out_dir), dq_rules(results["14"], out_dir), naive_vs_clean(plant, out_dir),
        lost_time(results["17"], out_dir), trade_coverage(results["18"], out_dir),
    ]
