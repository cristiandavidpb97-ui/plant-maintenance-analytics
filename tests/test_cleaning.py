"""The cleaned model against the answer key of the simulator: how much of the truth does the SQL recover?"""

import pytest


def metric(validation, metric_id: str):
    return validation["plant"].set_index("metric_id").loc[metric_id]


def test_no_order_is_lost_or_invented(validation):
    row = metric(validation, "work_orders")
    assert row.clean_value == row.true_value
    assert row.naive_value > row.true_value          # the raw files count duplicated orders twice


def test_breakdowns_are_counted_exactly(validation):
    row = metric(validation, "failures")
    assert row.clean_value == row.true_value
    assert row.naive_value < row.true_value          # some breakdowns were filed as preventive work


@pytest.mark.parametrize(("metric_id", "tolerance_pct"), [
    ("mtbf_hours", 1.0), ("availability", 0.1), ("mttr_hours", 2.0), ("unplanned_downtime_hours", 3.0),
    ("maintenance_cost", 0.5), ("pm_compliance", 0.01),
])
def test_cleaned_indicators_are_close_to_the_truth(validation, metric_id, tolerance_pct):
    assert abs(metric(validation, metric_id).clean_error_pct) <= tolerance_pct


def test_the_naive_reading_is_badly_wrong(validation):
    """The trap is real: without the cleaning, a few mistyped years multiply the repair time."""
    assert metric(validation, "mttr_hours").naive_error_pct > 100
    assert metric(validation, "unplanned_downtime_hours").naive_error_pct > 100
    assert metric(validation, "availability").naive_error_pct < -5


def test_order_level_repairs(validation):
    acc = validation["orders"].set_index("check").accuracy_pct
    assert acc["Tipo de orden"] == 100
    assert acc["Equipo (órdenes con equipo resuelto)"] == 100
    assert acc["Técnico (órdenes con técnico)"] == 100
    assert acc["Fecha de inicio (± 1 min)"] == 100
    assert acc["Fecha de fin (± 1 min)"] > 99
    assert acc["Fecha de fin imputada (± 30 min)"] > 90
    assert acc["Componente: todos los correctivos"] > 95
    assert 85 < acc["Componente: inferido de la descripción"] < 100     # keyword inference is good, not perfect


def test_rules_find_what_was_planted(validation):
    inj = validation["injected"].set_index("rule_id")
    for rule in ("R02", "R05", "R06", "R07", "R08", "R09", "R11", "R13", "R15", "R18"):
        assert inj.loc[rule, "difference"] == 0, rule
    assert abs(inj.loc["R03", "difference"]) <= 0.02 * inj.loc["R03", "injected"]


def test_machine_month_grain(validation):
    fit = validation["asset_month"]
    assert fit["failures_exact_pct"] > 98
    assert fit["failures_within_1_pct"] == 100
    assert fit["unplanned_hours_corr"] > 0.99


def test_every_class_is_within_three_percent(validation):
    assert validation["classes"].mtbf_error_pct.abs().max() < 3
