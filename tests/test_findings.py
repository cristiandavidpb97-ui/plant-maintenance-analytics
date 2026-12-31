"""The patterns planted in the simulator must come back out of the SQL queries."""

import pandas as pd


def test_every_query_returns_rows(query_results):
    from pma import paths

    assert len(query_results) == len(list(paths.SQL_ANALYSIS.glob("*.sql"))) >= 18
    for number, df in query_results.items():
        assert len(df) > 0, number


def test_indicators_are_ratios_of_sums(query_results, built):
    """MTBF of the plant = all operating hours / all breakdowns, not a mean of monthly MTBFs."""
    from pma import warehouse

    q01 = query_results["01"]
    plant = warehouse.query("select sum(operating_hours) / sum(failures) as mtbf from marts.kpi_asset_month").mtbf[0]
    weighted = (q01.mtbf_hours * q01.failures).sum() / q01.failures.sum()
    assert abs(weighted - plant) < 0.5
    assert abs(q01.mtbf_hours.mean() - plant) > 0.5         # the naive mean of ratios gives another number


def test_pareto_is_cumulative(query_results):
    q02 = query_results["02"]
    assert q02.cumulative_pct.is_monotonic_increasing
    assert q02.share_pct.is_monotonic_decreasing
    assert q02.cumulative_pct.iloc[14] > 40                  # fifteen machines carry a large part of the cost


def test_planted_bad_actors_stand_out(query_results):
    q03 = query_results["03"]
    found = set(zip(q03.asset_id, q03.system_id, strict=True))
    assert {("IN-04", "CTL"), ("BT-05", "MEC"), ("CO-02", "MEC")} <= found
    assert q03.times_the_peers.iloc[0] > 2


def test_night_shift_responds_slower(query_results):
    q04 = query_results["04"].set_index("shift_name")
    assert q04.loc["Noche", "median_response_min"] > 1.5 * q04.loc["Mañana", "median_response_min"]
    assert (q04.mean_repair_hours > 2 * q04.median_repair_hours).all()     # skewed: the mean is not the typical repair


def test_skipped_preventive_work_shows_up_later(query_results):
    q05 = query_results["05"]
    q05["month_start"] = pd.to_datetime(q05.month_start)
    low = q05[q05.pm_compliance_pct < 60]
    assert set(low.month_start.dt.strftime("%Y-%m")) == {"2025-06", "2025-07", "2025-08", "2025-09"}
    before = q05[q05.month_start < "2025-06-01"].failures_per_1000h.mean()
    after = q05[(q05.month_start >= "2025-07-01") & (q05.month_start <= "2025-11-01")].failures_per_1000h.mean()
    recovered = q05[q05.month_start >= "2026-01-01"].failures_per_1000h.mean()
    assert after > 1.2 * before
    assert recovered < 1.1 * before


def test_spare_part_shortage_is_visible(query_results):
    q06 = query_results["06"]
    peak = pd.to_datetime(q06.loc[q06.waits_over_8h_3m_pct.idxmax(), "month_start"])
    assert pd.Timestamp("2025-03-01") <= peak <= pd.Timestamp("2025-06-01")
    assert q06.waits_over_8h_3m_pct.max() > 2 * q06.waits_over_8h_3m_pct.median()


def test_redesign_worked_and_the_control_group_did_not_move(query_results):
    q07 = query_results["07"]
    machine = q07[q07.machine_group == "PH-07"].sort_values("period").failures_per_1000h.tolist()
    peers = q07[q07.machine_group != "PH-07"].sort_values("period").failures_per_1000h.tolist()
    assert machine[1] < 0.5 * machine[0]
    assert abs(peers[1] / peers[0] - 1) < 0.35


def test_hoses_fail_again(query_results):
    q08 = query_results["08"]
    assert q08.iloc[0].component == "Mangueras y racores"
    assert q08.iloc[0].repeat_pct > 20
    assert q08.iloc[1:].repeat_pct.max() < 10


def test_instrument_breakdowns_wait_for_the_day_shift(query_results):
    q18 = query_results["18"]
    ins = q18[q18.trade == "Instrumentación"].set_index("shift_name").mean_hours_lost
    assert ins["Tarde"] > 1.4 * ins["Mañana"]
    assert ins["Noche"] > 1.4 * ins["Mañana"]


def test_findings_text_is_built_from_numbers(built):
    from pma import findings

    f = findings.compute()
    sentences = findings.summary(f)
    assert len(sentences) == 7
    assert all(any(ch.isdigit() for ch in s) for s in sentences)
    assert len(findings.sections(f)) == 8
    assert (f["presets"].npv > 0).all()
