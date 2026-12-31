"""The Power BI project (powerbi/mantenimiento_planta.pbip): written from the kit, valid against Microsoft's schemas, every
reference resolves, the checks catch broken projects, and the copy in the repository is the one the generator writes."""

from __future__ import annotations

import json
import os
import shutil

import pandas as pd
import pytest

from pma import paths, pbip_check, powerbi_kit, powerbi_pbip

NAME = powerbi_pbip.NAME
MODEL = f"{NAME}.SemanticModel/definition"


@pytest.fixture(scope="module")
def generated(built, tmp_path_factory):
    """A fresh project, written with the data folder the repository copy has."""
    out = tmp_path_factory.mktemp("pbip")
    powerbi_pbip.write_all(out=out, folder=powerbi_pbip.current_folder() or powerbi_pbip.DEFAULT_FOLDER)
    return out


def test_generated_project_passes_every_check(generated):
    assert pbip_check.check(generated) == []


def test_project_has_what_the_kit_has(generated):
    assert pbip_check.summary(generated) == {
        "tables": len(powerbi_kit.TABLES) + 1,  # and the measure table
        "data_tables": len(powerbi_kit.TABLES),
        "relationships": len(powerbi_kit.RELATIONSHIPS),
        "measures": 37,
        "pages": 3,
        "visuals": 38,
    }


def test_measures_are_the_ones_of_medidas_dax(generated):
    """Same names, in the same order, and the same DAX, whitespace aside: the project cannot drift from the kit. The kit
    side is cut here with a plain split of the DEFINE block, not with the parser that wrote the project."""

    def words(lines) -> list[str]:
        return " ".join(x for x in lines if x.strip() and not x.strip().startswith("//")).split()

    model = pbip_check.read_model(generated / MODEL)
    in_model = {name: words(m["expression"].splitlines()) for name, m in model["tables"]["Medidas"]["measures"].items()}
    text = (paths.ROOT / "powerbi" / "medidas.dax").read_text(encoding="utf-8")
    define = text.split("\nDEFINE", 1)[1].split("\nEVALUATE", 1)[0]
    in_kit = {}
    for chunk in define.split("MEASURE Medidas[")[1:]:
        name, body = chunk.split("] =", 1)
        in_kit[name] = words(body.splitlines())
    assert list(in_model) == list(in_kit)
    for name, expected in in_kit.items():
        assert in_model[name] == expected, name


def test_a_comment_inside_a_measure_stays_in_it(tmp_path):
    dax = tmp_path / "medidas.dax"
    dax.write_text("DEFINE\n    // ---------- Grupo\n    // Descripción.\n    MEASURE Medidas[A] =\n        VAR x = 1\n"
                   "        // dentro de la medida\n        RETURN\n            x\n    MEASURE Medidas[B] = 2\nEVALUATE {1}\n",
                   encoding="utf-8")
    a, b = powerbi_pbip.read_measures(dax)
    assert a["expression"].splitlines() == ["VAR x = 1", "// dentro de la medida", "RETURN", "    x"]
    assert (a["folder"], a["description"], b["expression"]) == ("Grupo", "Descripción.", "2")


def test_model_types_and_relationships_follow_the_kit(generated):
    model = pbip_check.read_model(generated / MODEL)
    pairs = {(*pbip_check.split_ref(r["fromColumn"]), *pbip_check.split_ref(r["toColumn"])) for r in model["relationships"]}
    assert pairs == set(powerbi_kit.RELATIONSHIPS)
    kit = (paths.ROOT / "powerbi" / "consultas_M.pq").read_text(encoding="utf-8")
    for name in powerbi_kit.TABLES:
        source = model["tables"][name]["partitions"][name]["source"]
        assert source.splitlines() == powerbi_kit.m_query_lines(name), name
        assert source in kit, name
    assert model["tables"]["dim_date"]["properties"]["dataCategory"] == "Time"
    assert model["tables"]["dim_date"]["columns"]["date_day"].get("isKey")


def test_the_guide_quotes_the_pareto_share(built):
    """The guide explains the Pareto without a Top 10 filter with the accumulated share of the tenth machine. It is the
    DAX of [% acumulado del costo] done with pandas: orders, downtime and parts issued without an order, per machine."""
    orders = pd.read_csv(paths.EXPORTS / "fct_work_orders.csv", usecols=["asset_id", "maintenance_cost", "downtime_cost"])
    parts = pd.read_csv(paths.EXPORTS / "fct_parts_usage.csv", usecols=["asset_id", "line_cost", "order_match"])
    cost = orders.groupby("asset_id")[["maintenance_cost", "downtime_cost"]].sum().sum(axis=1)
    cost = cost.add(parts[parts.order_match != "OK"].groupby("asset_id").line_cost.sum(), fill_value=0)
    cost = cost.drop("DESCONOCIDO").sort_values(ascending=False)
    tenth = 100 * cost.iloc[:10].sum() / cost.sum()
    guide = (paths.ROOT / "powerbi" / "GUIA_POWERBI.md").read_text(encoding="utf-8")
    assert f"{tenth:.0f} % en la décima" in guide


def test_committed_project_is_the_generated_one(built):
    """Like the README test. The pipeline does not rewrite the project, so this compares the repository copy with what
    the generator writes now. If it fails, run `python scripts/pbip.py`; if you changed the report in Power BI Desktop on
    purpose, carry the change into src/pma/powerbi_pbip.py."""
    stale = powerbi_pbip.stale_files()
    assert stale == [], f"{len(stale)} files of powerbi/ are not what the generator writes, e.g. {stale[:3]}"
    if os.environ.get("CI"):
        # on your computer the parameter may point to your own folder; what reaches the repository holds the default
        assert powerbi_pbip.current_folder() == powerbi_pbip.DEFAULT_FOLDER, "the data folder of your computer was committed"


def test_the_data_folder(built, tmp_path):
    """It survives writing the project again, ends without a separator, and must be a full Windows path."""
    powerbi_pbip.write_all(out=tmp_path, folder="D:\\datos\\exports\\powerbi\\")
    powerbi_pbip.write_all(out=tmp_path)
    assert powerbi_pbip.current_folder(tmp_path) == "D:\\datos\\exports\\powerbi"
    assert powerbi_pbip.check_folder("\\\\servidor\\datos\\exports") == "\\\\servidor\\datos\\exports"
    assert powerbi_pbip.check_folder("D:/datos/exports/") == "D:/datos/exports"
    for wrong in ("exports\\powerbi", "datos/exports", 'C:\\con "comillas"'):
        with pytest.raises(ValueError):
            powerbi_pbip.write_all(out=tmp_path, folder=wrong)
    # a folder typed by hand that Power Query cannot use: the comparison says so instead of failing
    expressions = tmp_path / MODEL / "expressions.tmdl"
    expressions.write_text(expressions.read_text(encoding="utf-8").replace("D:\\datos\\exports\\powerbi", "exports"),
                           encoding="utf-8")
    assert powerbi_pbip.stale_files(tmp_path) == [f"{MODEL}/expressions.tmdl"]


def test_a_project_saved_by_desktop_is_not_overwritten(built, tmp_path):
    powerbi_pbip.write_all(out=tmp_path)
    model = tmp_path / MODEL / "model.tmdl"
    model.write_text(model.read_text(encoding="utf-8") + "annotation PBIDesktopVersion = 2.150.0.0\n", encoding="utf-8")
    with pytest.raises(powerbi_pbip.SavedByDesktop):
        powerbi_pbip.write_all(out=tmp_path)
    assert "PBIDesktopVersion" in model.read_text(encoding="utf-8")  # untouched
    powerbi_pbip.write_all(out=tmp_path, force=True)
    assert "PBIDesktopVersion" not in model.read_text(encoding="utf-8")
    # what Desktop leaves next to the definition does not block the next write
    (tmp_path / f"{NAME}.SemanticModel" / "diagramLayout.json").write_text("{}", encoding="utf-8")
    assert not powerbi_pbip.saved_by_desktop(tmp_path)
    powerbi_pbip.write_all(out=tmp_path)


def _break(project, rel: str, old: str, new: str) -> None:
    path = project / rel
    text = path.read_text(encoding="utf-8")
    assert old in text, (rel, old)
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _break_visual(project, visual_type: str, change) -> None:
    """Apply `change` to the JSON of the first visual of that type."""
    for path in sorted((project / f"{NAME}.Report/definition/pages").glob("*/visuals/*/visual.json")):
        visual = json.loads(path.read_text(encoding="utf-8"))
        if visual["visual"]["visualType"] == visual_type:
            change(visual)
            path.write_text(json.dumps(visual, ensure_ascii=False, indent=2), encoding="utf-8")
            return
    raise LookupError(visual_type)


def _measure_of_card(visual: dict) -> dict:
    return visual["visual"]["query"]["queryState"]["Values"]["projections"][0]["field"]["Measure"]


def _excluded_value(visual: dict) -> dict:
    return visual["filterConfig"]["filters"][0]["filter"]["Where"][0]["Condition"]["Not"]["Expression"]["In"]["Values"][0][0]["Literal"]


def _text_column_as_integer(project) -> None:
    _break(project, f"{MODEL}/tables/dim_asset.tmdl", '{"asset_name", type text}', '{"asset_name", Int64.Type}')
    _break(project, f"{MODEL}/tables/dim_asset.tmdl", "column asset_name\n\t\tdataType: string", "column asset_name\n\t\tdataType: int64")


# each break, and words its report must contain
BREAKS = {
    "a property the schema does not allow": (lambda p: _break_visual(p, "card", lambda v: v["visual"].update({"x": 1})),
                                             "Additional properties are not allowed"),
    "a column the DAX uses and does not exist": (lambda p: _break(p, f"{MODEL}/tables/Medidas.tmdl", "fct_asset_shift[scheduled_hours]",
                                                                  "fct_asset_shift[horas]"), "fct_asset_shift[horas] no existe"),
    "a measure a visual uses and does not exist": (lambda p: _break_visual(p, "card", lambda v: _measure_of_card(v).update({"Property": "Fallaz"})),
                                                   "medida inexistente [Fallaz]"),
    "a measure cut in two": (lambda p: _break(p, f"{MODEL}/tables/Medidas.tmdl", "\t\t\tRETURN\n\t\t\t    CALCULATE ( DIVIDE ( [Horas de operación]",
                                              "\t\t\tCALCULATE ( DIVIDE ( [Horas de operación]"), "le falta RETURN"),
    "spaces instead of tabs": (lambda p: _break(p, f"{MODEL}/tables/dim_shift.tmdl", "\tcolumn shift_id", "    column shift_id"),
                               "la sangría debe ser con tabuladores"),
    "a misspelt property": (lambda p: _break(p, f"{MODEL}/tables/dim_shift.tmdl", "formatString: 0", "formatStrin: 0"),
                            "propiedad desconocida formatStrin"),
    "a relationship between columns of different types": (lambda p: _break(p, f"{MODEL}/relationships.tmdl", "toColumn: dim_shift.shift_id",
                                                                           "toColumn: dim_shift.sort_order"), "tipos distintos"),
    "a type Power Query cannot apply to the data": (_text_column_as_integer, "no convierten a Int64.Type"),
    "a query that reads another file": (lambda p: _break(p, f"{MODEL}/tables/dim_shift.tmdl", '"\\dim_shift.csv"', '"\\dim_order_type.csv"'),
                                        "su consulta no lee dim_shift.csv"),
    "a filter value that is not in the data": (lambda p: _break_visual(p, "scatterChart", lambda v: _excluded_value(v).update({"Value": "'DESCONOCID'"})),
                                               "'DESCONOCID', que no está en dim_asset[asset_id]"),
    "two visuals on top of each other": (lambda p: _break_visual(p, "card", lambda v: v["position"].update({"y": 300})), "se superponen"),
    "a broken JSON file": (lambda p: (p / f"{NAME}.Report/definition/report.json").write_text("{", encoding="utf-8"), "JSON inválido"),
}


@pytest.mark.parametrize("what", list(BREAKS))
def test_checks_catch_a_broken_project(generated, tmp_path, what):
    """The checks are only worth something if they fail: each of these breaks must be reported, and with its reason."""
    project = tmp_path / "project"
    shutil.copytree(generated, project)
    breaking, reason = BREAKS[what]
    breaking(project)
    problems = pbip_check.check(project)
    assert any(reason in p for p in problems), (what, problems[:5])
