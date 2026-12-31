"""Exports, Power BI kit and app: what leaves the repository must agree with what is inside it."""

import json
import re

import pandas as pd
import pytest

from pma import export, paths, powerbi_kit

KIT = paths.ROOT / "powerbi"


def test_exports_match_the_warehouse(built):
    from pma import warehouse

    for name in export.TABLES:
        rows = warehouse.query(f"select count(*) as n from marts.{name}").n[0]
        with open(paths.EXPORTS / f"{name}.csv", encoding="utf-8") as f:
            header = f.readline()
        assert header.strip(), name
        assert len(pd.read_csv(paths.EXPORTS / f"{name}.csv", usecols=[0])) == rows, name


def test_star_schema_keys_resolve(built):
    """Every key of every fact table exists in its dimension (the same check dbt runs, here on the CSV files)."""
    cache: dict[str, pd.DataFrame] = {}

    def table(name: str) -> pd.DataFrame:
        if name not in cache:
            cache[name] = pd.read_csv(paths.EXPORTS / f"{name}.csv", low_memory=False)
        return cache[name]

    for fact, column, dim, key in powerbi_kit.RELATIONSHIPS:
        assert table(dim)[key].is_unique, (dim, key)
        missing = set(table(fact)[column].dropna()) - set(table(dim)[key])
        assert not missing, (fact, column, list(missing)[:3])


def test_m_queries_cover_every_table_and_column(built):
    text = (KIT / "consultas_M.pq").read_text(encoding="utf-8")
    for name in powerbi_kit.TABLES:
        assert f'"\\{name}.csv"' in text
        block = text.split(f"// ===== {name} ")[1].split("// =====")[0]
        for column in pd.read_csv(paths.EXPORTS / f"{name}.csv", nrows=1).columns:
            assert f'{{"{column}", ' in block, (name, column)
    assert text.count("type logical") >= 10 and text.count("Currency.Type") >= 8


def test_dax_only_uses_columns_that_exist(built):
    text = (KIT / "medidas.dax").read_text(encoding="utf-8")
    columns = {name: set(pd.read_csv(paths.EXPORTS / f"{name}.csv", nrows=1).columns) for name in powerbi_kit.TABLES}
    used = set(re.findall(r"\b((?:dim|fct|kpi|dq)_[a-z_]+)\[([a-z_0-9]+)\]", text))
    assert len(used) > 20
    for table, column in used:
        assert column in columns[table], f"{table}[{column}]"
    measures = re.findall(r"MEASURE Medidas\[([^\]]+)\]", text)
    assert len(measures) == len(set(measures)) == 37
    for reference in set(re.findall(r"(?<![A-Za-z_\]])\[([^\]@]+)\]", text)):
        assert reference in measures, reference


def test_expected_values_follow_the_data(built, query_results):
    expected = pd.read_csv(KIT / "valores_esperados.csv")
    plant = expected[expected.filtros == "Sin filtros"].set_index("medida").valor_esperado
    info = json.loads((paths.EXPORTS / "build_info.json").read_text(encoding="utf-8"))
    assert info["models"] == 40 and info["tests"] >= 180 and info["dimensions"] == 9 and info["facts"] == 5
    q01 = query_results["01"]
    assert plant["Fallas"] == q01.failures.sum()
    impact = pd.read_csv(paths.EXPORTS / "dq_kpi_impact.csv").set_index("metric_id").clean_value
    assert plant["MTBF (h)"] == pytest.approx(impact["mtbf_hours"], abs=0.06)
    assert plant["Disponibilidad"] == pytest.approx(impact["availability"], abs=0.006)
    assert plant["Costo de mantenimiento"] == pytest.approx(impact["maintenance_cost"], rel=1e-6)


def test_the_power_bi_guide_quotes_the_expected_values(built):
    guide = (KIT / "GUIA_POWERBI.md").read_text(encoding="utf-8")
    expected = pd.read_csv(KIT / "valores_esperados.csv")

    def es(x: float, d: int) -> str:
        return f"{x:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")

    for context in ("Sin filtros", "Año = 2025", "Área = Inyección", "Máquina = PH-07"):
        v = expected[expected.filtros == context].set_index("medida").valor_esperado
        row = f"| {context} | {es(v['Fallas'], 0)} | {es(v['Disponibilidad'], 2)} % | {es(v['MTBF (h)'], 1)} | {es(v['MTTR (h)'], 2)} |"
        assert row in guide, row
    assert f"Las {len(powerbi_kit.RELATIONSHIPS)} relaciones" in guide and f"las {len(powerbi_kit.TABLES)} tablas" in guide


@pytest.mark.parametrize("page", ["Home.py", "pages/1_Confiabilidad.py", "pages/2_Costos.py", "pages/3_Preventivo.py",
                                  "pages/4_Calidad_de_datos.py", "pages/5_Simulador.py"])
def test_app_pages_run(built, page, monkeypatch):
    testing = pytest.importorskip("streamlit.testing.v1")
    # `streamlit run app/Home.py` puts the app folder on the import path; the test harness of older versions does not.
    monkeypatch.syspath_prepend(str(paths.ROOT / "app"))
    app = testing.AppTest.from_file(str(paths.ROOT / "app" / page), default_timeout=120).run()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.metric) >= 4


def test_sql_exercises_have_working_solutions(built):
    """Every solution of docs/EJERCICIOS_SQL.md runs and returns rows."""
    from pma import warehouse

    text = (paths.ROOT / "docs" / "EJERCICIOS_SQL.md").read_text(encoding="utf-8")
    solutions = re.findall(r"```sql\n(.*?)```", text, flags=re.S)
    assert len(solutions) == 12
    for number, sql in enumerate(solutions, 1):
        assert len(warehouse.query(sql)) > 0, number


def test_readme_quotes_the_current_numbers(built):
    """The figures of the README come from the data; if the data changes, this test says which line is stale."""
    from pma import findings

    readme = (paths.ROOT / "README.md").read_text(encoding="utf-8")
    f = findings.compute()
    plant, quality = f["plant"], f["quality"]
    info = json.loads((paths.EXPORTS / "build_info.json").read_text(encoding="utf-8"))
    for text in (f"{plant['machines']} machines", f"{plant['work_orders']:,} work orders", f"({plant['failures']:,})",
                 f"MTBF {plant['mtbf_hours']:.0f} h", f"MTTR {plant['mttr_hours']:.1f} h", f"Availability {plant['availability_pct']:.1f} %",
                 f"mean repair time is {quality['mttr_naive']:.1f} hours", f"{quality['rows_affected']:,} problem rows",
                 f"repaired {quality['fixed_pct']:.0f} %", f"**{info['tests']} dbt data tests**", f"{info['models']} dbt models",
                 f"**{info['rules']} rules**", f"{f['pareto']['machines_for_80_pct']} of {plant['machines']} machines",
                 f"fell {f['redesign']['drop_pct']:.0f} %", f"rose {f['pm']['increase_pct']:.0f} %",
                 f"{f['repeat']['repeat_pct']:.0f} % of hose failures"):
        assert text in readme, text


def test_charts_use_the_bundled_typeface():
    """Charts must look the same on Windows, Linux and CI, so the typeface and its licence ship with the repository."""
    from pathlib import Path

    from matplotlib import font_manager as fm

    from pma import plots  # noqa: F401  (importing it registers the fonts)

    for weight in ("normal", "bold"):
        found = Path(fm.findfont(fm.FontProperties(family="Inter", weight=weight), fallback_to_default=False))
        assert found.parent == paths.FONTS, found
    assert "SIL OPEN FONT LICENSE" in (paths.FONTS / "OFL.txt").read_text(encoding="utf-8")


def test_links_between_documents_resolve():
    """Every relative link of every Markdown file points to a file that exists."""
    documents = [paths.ROOT / "README.md", paths.ROOT / "WHAT_I_BUILT.md", *sorted((paths.ROOT / "docs").glob("*.md")),
                 paths.ROOT / "powerbi" / "GUIA_POWERBI.md"]
    assert len(documents) >= 12
    for document in documents:
        for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", document.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            assert (document.parent / target).exists(), f"{document.name}: {target}"
