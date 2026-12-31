"""The simulator: reproducible, internally consistent and honest about what it writes."""

import copy
import hashlib

import pandas as pd
import pytest

from pma import paths
from pma.simulate import dirty, simulate, truth


@pytest.fixture(scope="module")
def small_cfg() -> dict:
    cfg = copy.deepcopy(paths.load_config())
    cfg["period"]["end"] = "2024-04-30"
    return cfg


@pytest.fixture(scope="module")
def small_run(small_cfg) -> dict:
    return simulate(small_cfg)


def fingerprint(res: dict) -> str:
    text = "|".join(f"{o['order_number']},{o['asset_id']},{o['order_type']},{o['created_at']},{o['finished_at']}" for o in res["orders"])
    return hashlib.md5(text.encode()).hexdigest()


def test_same_seed_gives_the_same_plant(small_cfg, small_run):
    assert fingerprint(simulate(small_cfg)) == fingerprint(small_run)


def test_another_seed_gives_another_plant(small_cfg, small_run):
    other = copy.deepcopy(small_cfg)
    other["seed"] += 1
    assert fingerprint(simulate(other)) != fingerprint(small_run)


def test_order_numbers_are_unique_and_follow_creation(small_run):
    orders = small_run["orders"]
    numbers = [o["order_number"] for o in orders]
    assert len(numbers) == len(set(numbers))
    assert numbers == sorted(numbers)
    created = [o["created_at"] for o in orders]
    assert created == sorted(created)


def test_nothing_happens_after_the_export_date(small_run):
    end = small_run["plant"].t_end
    for o in small_run["orders"]:
        for key in ("created_at", "reported_at", "started_at", "finished_at"):
            assert o[key] is None or o[key] <= end, (o["order_number"], key)


def test_times_of_an_order_are_in_order(small_run):
    for o in small_run["orders"]:
        if o["started_at"] and o["finished_at"]:
            assert o["finished_at"] >= o["started_at"], o["order_number"]
        if o["order_type"] == "CORRECTIVO_EMERGENCIA":
            assert o["machine_stopped"] and o["failure_at"] <= o["reported_at"]
            if o["started_at"]:
                assert o["started_at"] >= o["reported_at"]


def test_a_stopped_machine_cannot_fail_again(small_run):
    """Unplanned downtime intervals of one machine never overlap."""
    by_asset: dict[str, list] = {}
    for d in small_run["downtime"]:
        if d["kind"] == "UNPLANNED":
            by_asset.setdefault(d["asset_id"], []).append((d["start"], d["end"]))
    for asset, intervals in by_asset.items():
        intervals.sort()
        for (_, end_a), (start_b, _) in zip(intervals, intervals[1:], strict=False):
            assert start_b >= end_a, asset


def test_shift_hours_add_up(small_run):
    tables = truth.build(small_run)
    shifts = tables["asset_shift"]
    total = shifts.unplanned_down_hours + shifts.planned_down_hours + shifts.operating_hours
    assert (total - shifts.scheduled_hours).abs().max() < 1e-3      # the table is stored with four decimals
    assert (shifts.operating_hours >= 0).all()
    assert tables["asset_month"].failures.sum() == sum(1 for d in small_run["downtime"] if d["kind"] == "UNPLANNED")


def test_text_normalisation_matches_the_sql_macro():
    assert dirty.normalize("  Válvula   de alivio. ") == "VALVULA DE ALIVIO"
    assert dirty.normalize("Se dispara por temperatura: motor") == "SE DISPARA POR TEMPERATURA MOTOR"
    assert dirty.normalize("J. Ramírez") == "J RAMIREZ"


def test_money_and_decimal_formats():
    assert dirty.money_co(1234567) == "$ 1.234.567"
    assert dirty.dec_co(2.5) == "2,50"


def test_raw_files_and_answer_key_describe_the_same_orders():
    """The committed raw exports and the committed truth come from the same run."""
    from pma.load import read_raw

    raw = pd.concat([read_raw(t).iloc[:, 0] for t in ("cmms_ordenes_2024", "cmms_ordenes_2025", "cmms_ordenes_2026")])
    raw = raw[raw.str.match(r"^OT-\d{4}-\d{6}$", na=False)]
    answer = pd.read_csv(paths.DATA_TRUTH / "work_orders.csv", usecols=["order_number"])
    assert set(raw) == set(answer.order_number)
    assert len(raw) > len(answer)                                    # the exports contain duplicated orders
