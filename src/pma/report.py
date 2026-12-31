"""PDF report in Spanish: the findings with their figures, ready to hand to a maintenance manager."""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import findings, paths

INK, INK2, MUTED, LINE, BLUE = colors.HexColor("#1f2933"), colors.HexColor("#52606d"), colors.HexColor("#7b8794"), colors.HexColor("#d9dee4"), colors.HexColor("#1c5cab")
WIDTH = A4[0] - 36 * mm

H1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=INK, spaceAfter=4)
SUB = ParagraphStyle("sub", fontName="Helvetica", fontSize=10.5, leading=14, textColor=INK2, spaceAfter=10)
H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=13.5, leading=17, textColor=INK, spaceBefore=10, spaceAfter=5)
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14.2, textColor=INK, spaceAfter=6, alignment=TA_LEFT)
SMALL = ParagraphStyle("small", fontName="Helvetica", fontSize=8.5, leading=11.5, textColor=MUTED, spaceAfter=4)
CELL = ParagraphStyle("cell", fontName="Helvetica", fontSize=9, leading=11.5, textColor=INK)
CELL_B = ParagraphStyle("cellb", fontName="Helvetica-Bold", fontSize=9, leading=11.5, textColor=INK)
KPI_L = ParagraphStyle("kpil", fontName="Helvetica", fontSize=8.5, leading=11, textColor=INK2)
KPI_V = ParagraphStyle("kpiv", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=INK)


def figure(name: str, width: float = WIDTH):
    path = paths.FIGURES / f"{name}.png"
    from PIL import Image as PilImage

    with PilImage.open(path) as im:
        ratio = im.height / im.width
    return Image(str(path), width=width, height=width * ratio)


def kpi_table(f: dict) -> Table:
    pl, n = f["plant"], findings.n
    items = [("Disponibilidad", f"{n(pl['availability_pct'], 1)} %"), ("MTBF", f"{n(pl['mtbf_hours'])} h"), ("MTTR", f"{n(pl['mttr_hours'], 1)} h"),
             ("Fallas al año", n(pl["failures_per_year"])), ("Mantenimiento al año", f"{n(pl['maintenance_cost_per_year'] / 1e6)} M COP"),
             ("Producción perdida al año", f"{n(pl['downtime_cost_per_year'] / 1e6)} M COP")]
    cells = [[[Paragraph(label, KPI_L), Paragraph(value, KPI_V)] for label, value in items[:3]],
             [[Paragraph(label, KPI_L), Paragraph(value, KPI_V)] for label, value in items[3:]]]
    t = Table(cells, colWidths=[WIDTH / 3] * 3)
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.6, LINE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return t


def cases_table(f: dict) -> Table:
    n = findings.n
    head = [Paragraph(h, CELL_B) for h in ("Caso", "Supuesto", "Inversión", "Costo anual", "Ahorro neto anual", "VPN a 3 años", "Recuperación")]
    rows = [head]
    for r in f["presets"].itertuples():
        what = f"{n(100 * r.failure_reduction)} % menos fallas" if r.failure_reduction else f"Paros {n(100 * r.downtime_reduction)} % más cortos"
        back = "Inmediata" if r.investment == 0 else f"{n(r.payback_months, 1)} meses"
        rows.append([Paragraph(r.title, CELL), Paragraph(what, CELL), Paragraph(n(r.investment / 1e6), CELL), Paragraph(n(r.annual_cost / 1e6), CELL),
                     Paragraph(n(r.net_saving / 1e6), CELL_B), Paragraph(n(r.npv / 1e6), CELL), Paragraph(back, CELL)])
    t = Table(rows, colWidths=[WIDTH * w for w in (0.27, 0.16, 0.10, 0.10, 0.12, 0.10, 0.15)], repeatRows=1)
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.8, INK2), ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 5),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return t


@contextmanager
def dated_like_the_data():
    """A PDF records when it was made. Dating it with the last day of the data, not with the clock,
    means the same data always gives the same file."""
    end = datetime.fromisoformat(str(paths.load_config()["period"]["end"])).replace(hour=12, tzinfo=timezone.utc)
    before = os.environ.get("SOURCE_DATE_EPOCH")
    os.environ["SOURCE_DATE_EPOCH"] = str(int(end.timestamp()))
    try:
        yield
    finally:
        if before is None:
            os.environ.pop("SOURCE_DATE_EPOCH", None)
        else:
            os.environ["SOURCE_DATE_EPOCH"] = before


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 11 * mm, "Informe de confiabilidad y costos de mantenimiento · datos simulados de una planta ficticia")
    canvas.drawRightString(A4[0] - 18 * mm, 11 * mm, f"Página {doc.page}")
    canvas.restoreState()


def build(f: dict | None = None, path=None):
    f = f or findings.compute()
    path = path or paths.OUTPUTS / "informe_confiabilidad.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    pl, n = f["plant"], findings.n
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=17 * mm, bottomMargin=19 * mm,
                            title="Informe de confiabilidad y costos de mantenimiento", author="Cristian Pérez")
    story = [
        Paragraph("Informe de confiabilidad y costos de mantenimiento", H1),
        Paragraph(f"Autopartes del Altiplano (planta ficticia) · {pl['machines']} máquinas · {n(pl['work_orders'])} órdenes de trabajo · enero de 2024 a octubre de 2026", SUB),
        kpi_table(f), Spacer(1, 8),
        Paragraph("Lo que dicen los datos", H2),
    ]
    story += [Paragraph(f"{i}. {s}", BODY) for i, s in enumerate(findings.summary(f), 1)]
    story += [Paragraph("Qué vale la pena hacer", H2),
              Paragraph("Cuatro casos evaluados con el simulador de costos, a tres años y con una tasa de descuento del 12 %. Cifras en millones de COP. "
                        "Los porcentajes de mejora son supuestos; la línea base sale de los datos.", BODY),
              cases_table(f), Spacer(1, 6),
              Paragraph("La planta y sus datos son simulados. Los patrones de este informe se sembraron a propósito en el simulador y el análisis los recupera sin conocerlos; "
                        "eso permite medir qué tanto acierta el método.", SMALL),
              PageBreak(),
              Paragraph("Cómo se mueven los indicadores", H2), figure("01_tendencia_kpi"),
              Paragraph(f"MTBF = horas de operación entre el número de fallas. MTTR = duración media de la reparación de una falla ({n(pl['mttr_hours'], 1)} horas; "
                        f"la mediana es {n(pl['mttr_median_hours'], 1)} horas, porque unas pocas reparaciones muy largas suben la media). "
                        f"Disponibilidad = horas de operación entre horas programadas. El {n(pl['reactive_labour_pct'])} % de las horas hombre se va en trabajo reactivo.", BODY)]
    for sec in findings.sections(f):
        paragraphs = [Paragraph(p, BODY) for p in sec["paragraphs"]]
        story.append(KeepTogether([Paragraph(sec["title"], H2), figure(sec["figure"], WIDTH * 0.9), paragraphs[0]]))
        story += paragraphs[1:]
    story += [
        Paragraph("Método y límites", H2),
        Paragraph("Los archivos del CMMS, del almacén y de producción se cargan sin tocar en una base de datos; todas las reparaciones se hacen en SQL con dbt, con pruebas automáticas, "
                  "y terminan en un modelo estrella. Los mismos modelos corren en DuckDB y en PostgreSQL. Cada cifra de este informe sale de una consulta de la carpeta sql/analysis.", BODY),
        Paragraph("Límites: el costo de una hora de paro supone que toda hora parada es producción perdida; el tiempo de espera se deduce de las horas hombre y por eso incluye pausas por "
                  "fines de semana; los ahorros de los casos dependen de supuestos de mejora que hay que validar en planta.", BODY),
    ]
    with dated_like_the_data():
        doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return path
