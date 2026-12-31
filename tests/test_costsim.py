"""The cost simulator is plain arithmetic: every rule can be checked by hand."""

import pandas as pd
import pytest

from pma import costsim

BASE = costsim.Baseline(years=2.0, failures_per_year=100, downtime_hours_per_year=500, downtime_cost_per_year=500_000_000,
                        repair_cost_per_year=80_000_000)


def test_baseline_ratios():
    assert BASE.cost_per_downtime_hour == 1_000_000
    assert BASE.hours_per_failure == 5
    assert BASE.repair_cost_per_failure == 800_000


def test_doing_nothing_saves_nothing():
    r = costsim.evaluate(BASE, costsim.Scenario())
    assert r["net_saving"] == 0 and r["npv"] == 0 and r["payback_months"] is None


def test_fewer_failures_save_downtime_and_repairs():
    r = costsim.evaluate(BASE, costsim.Scenario(failure_reduction=0.2))
    assert r["failures_after"] == pytest.approx(80)
    assert r["downtime_saving"] == pytest.approx(100_000_000)
    assert r["repair_saving"] == pytest.approx(16_000_000)


def test_shorter_stops_save_downtime_only():
    r = costsim.evaluate(BASE, costsim.Scenario(downtime_reduction=0.1))
    assert r["downtime_saving"] == pytest.approx(50_000_000)
    assert r["repair_saving"] == 0
    assert r["failures_after"] == 100


def test_both_effects_multiply():
    r = costsim.evaluate(BASE, costsim.Scenario(failure_reduction=0.5, downtime_reduction=0.5))
    assert r["downtime_hours_after"] == pytest.approx(125)


def test_lost_share_scales_the_downtime_saving():
    full = costsim.evaluate(BASE, costsim.Scenario(failure_reduction=0.2))
    half = costsim.evaluate(BASE, costsim.Scenario(failure_reduction=0.2, lost_share=0.5))
    assert half["downtime_saving"] == pytest.approx(full["downtime_saving"] / 2)
    assert half["repair_saving"] == full["repair_saving"]


def test_payback_and_npv():
    sc = costsim.Scenario(failure_reduction=0.2, investment=58_000_000, horizon_years=3, discount_rate=0.10)
    r = costsim.evaluate(BASE, sc)
    assert r["net_saving"] == pytest.approx(116_000_000)
    assert r["payback_months"] == pytest.approx(6.0)
    expected = -58_000_000 + sum(116_000_000 / 1.1 ** t for t in (1, 2, 3))
    assert r["npv"] == pytest.approx(expected)
    flows = costsim.cash_flow_table(r, 0.10)
    assert flows.cumulative_discounted.iloc[-1] == pytest.approx(expected)
    assert list(flows.year) == [0, 1, 2, 3]


def test_a_bad_idea_never_pays_back():
    r = costsim.evaluate(BASE, costsim.Scenario(failure_reduction=0.01, investment=10_000_000, annual_cost=50_000_000))
    assert r["net_saving"] < 0 and r["payback_months"] is None and r["npv"] < 0


def test_more_improvement_is_never_worse():
    sc = costsim.Scenario(investment=20_000_000)
    grid = costsim.sensitivity(BASE, sc, [0, 0.1, 0.2, 0.3], [0, 0.1, 0.2])
    assert (grid.diff().dropna() >= 0).all().all()
    assert (grid.T.diff().dropna() >= 0).all().all()
    assert grid.iloc[0, 0] == pytest.approx(-20_000_000)


def test_break_even():
    sc = costsim.Scenario(investment=58_000_000, horizon_years=3, discount_rate=0.0)
    be = costsim.break_even_failure_reduction(BASE, sc)
    # savings per year = 580 M x share; three years must pay 58 M -> share = 1/30
    assert be == pytest.approx(1 / 30, abs=2e-4)
    assert costsim.break_even_failure_reduction(BASE, costsim.Scenario()) == 0.0
    assert costsim.break_even_failure_reduction(BASE, costsim.Scenario(annual_cost=10_000_000_000)) is None


@pytest.mark.parametrize("kwargs", [{"failure_reduction": 1.2}, {"downtime_reduction": -0.1}, {"lost_share": 2}, {"horizon_years": 0}])
def test_impossible_scenarios_are_rejected(kwargs):
    with pytest.raises(ValueError):
        costsim.Scenario(**kwargs)


def test_baseline_from_the_reporting_table():
    kac = pd.DataFrame({
        "asset_id": ["A-01", "A-01", "B-01", "DESCONOCIDO"], "component_id": ["X", "Y", "X", "X"], "failures": [10, 4, 6, 50],
        "unplanned_downtime_hours": [20.0, 8.0, 12.0, 0.0], "downtime_cost": [2e7, 8e6, 6e6, 0.0], "maintenance_cost": [1e6, 4e5, 6e5, 9e9],
    })
    everything = costsim.baseline(kac, years=2.0)
    assert everything.failures_per_year == 10                      # the unknown machine is left out
    only_a = costsim.baseline(kac, 2.0, assets=["A-01"])
    assert only_a.failures_per_year == 7 and only_a.downtime_hours_per_year == 14
    only_x = costsim.baseline(kac, 2.0, components=["X"])
    assert only_x.failures_per_year == 8
    with pytest.raises(ValueError):
        costsim.baseline(kac, 0)
