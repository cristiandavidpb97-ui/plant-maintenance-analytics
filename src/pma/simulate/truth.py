"""Turns the simulation result into tidy 'truth' tables (what really happened in the plant).

These tables are the answer key: the pipeline never reads them, the tests do.
"""

from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from . import catalog as cat
from .engine import Plant, hours, shift_of

MAINT_CAUSE = {"MEC": "Falla mecánica", "ELE": "Falla eléctrica", "INS": "Falla de instrumentación"}


def _windows_by_asset(plant: Plant) -> dict:
    out = {}
    for a in plant.assets:
        af = max(plant.start, a["install_date"])
        at = min(plant.end, a["retire_date"] or plant.end)
        out[a["asset_id"]] = plant.windows(a["area_id"], af, at)
    return out


def asset_shift_table(plant: Plant, downtime: list[dict]) -> pd.DataFrame:
    """Scheduled, unplanned-down and planned-down hours for every machine and scheduled shift."""
    wins = _windows_by_asset(plant)
    by_asset: dict[str, list] = {}
    for d in downtime:
        by_asset.setdefault(d["asset_id"], []).append((d["start"], d["end"], d["kind"]))
    rows = []
    for asset, ws in wins.items():
        ivs = sorted(by_asset.get(asset, []))
        j0 = 0
        for (s, e, sh, day) in ws:
            while j0 < len(ivs) and ivs[j0][1] <= s:
                j0 += 1
            un = pl = 0.0
            j = j0
            while j < len(ivs) and ivs[j][0] < e:
                ov = hours(min(e, ivs[j][1]) - max(s, ivs[j][0]))
                if ov > 0:
                    if ivs[j][2] == "UNPLANNED":
                        un += ov
                    else:
                        pl += ov
                j += 1
            total = min(8.0, un + pl)                 # a planned job can overlap the tail of a breakdown
            if un + pl > 8.0:
                pl = max(0.0, 8.0 - un)
            rows.append((asset, day, sh, 8.0, round(un, 4), round(pl, 4), round(8.0 - total, 4)))
    return pd.DataFrame(rows, columns=["asset_id", "date", "shift", "scheduled_hours", "unplanned_down_hours",
                                       "planned_down_hours", "operating_hours"])


def production_stops(plant: Plant, orders: list[dict], downtime: list[dict], rng) -> pd.DataFrame:
    """What production would log: maintenance stops (as seen by the operator) plus set-ups, material and quality stops."""
    wins = _windows_by_asset(plant)
    by_number = {o["order_number"]: o for o in orders}
    rows = []
    maint_by_asset: dict[str, list] = {}
    for d in downtime:
        maint_by_asset.setdefault(d["asset_id"], []).append((d["start"], d["end"]))
        ws = wins[d["asset_id"]]
        if not any(w[0] < d["end"] and w[1] > d["start"] for w in ws):
            continue                                   # work done outside production time is not a production stop
        o = by_number[d["order_number"]]
        if d["kind"] == "UNPLANNED":
            cause = MAINT_CAUSE[plant.cfg["components"][o["component_id"]]["specialty"]]
            start = d["start"]
            end = d["end"] + timedelta(minutes=float(rng.uniform(5, 25)))      # restart and first good part
        else:
            cause = "Mantenimiento programado"
            start, end = d["start"], d["end"]
        rows.append({"asset_id": d["asset_id"], "start": start, "end": end, "cause": cause,
                     "cause_group": "MANTENIMIENTO", "order_number": d["order_number"]})
    area_of = {a["asset_id"]: a["area_id"] for a in plant.assets}
    for asset, ws in wins.items():
        ivs = sorted(maint_by_asset.get(asset, []))
        starts = np.array([iv[0] for iv in ivs], dtype="datetime64[s]")
        specs = cat.OTHER_STOPS.get(area_of[asset], [])
        if not specs:
            continue
        n_w = len(ws)
        for cause, rate, median, sigma in specs:
            counts = rng.poisson(rate, n_w)
            for k in np.nonzero(counts)[0]:
                s, e = ws[k][0], ws[k][1]
                for _ in range(int(counts[k])):
                    st = s + timedelta(hours=float(rng.uniform(0, 7.5)))
                    en = min(e, st + timedelta(hours=float(median * np.exp(sigma * rng.standard_normal()))))
                    i = int(np.searchsorted(starts, np.datetime64(en, "s"))) if len(starts) else 0
                    clash = any(iv[0] < en and iv[1] > st for iv in ivs[max(0, i - 3):i + 1])
                    if not clash and hours(en - st) >= 0.08:
                        rows.append({"asset_id": asset, "start": st, "end": en, "cause": cause,
                                     "cause_group": "OPERACION", "order_number": None})
    df = pd.DataFrame(rows).sort_values(["start", "asset_id"]).reset_index(drop=True)
    df.insert(0, "stop_id", [f"P{n:07d}" for n in range(1, len(df) + 1)])
    df["shift"] = [shift_of(t) for t in df["start"]]
    return df


def build(res: dict) -> dict[str, pd.DataFrame]:
    plant: Plant = res["plant"]
    cfg = plant.cfg
    rng = np.random.default_rng(cfg["seed"] + 4)

    assets = pd.DataFrame(plant.assets).drop(columns=["frailty"])
    technicians = pd.DataFrame(plant.technicians)
    parts = pd.DataFrame([{"part_code": k, "description": v[0], "unit_cost_2024": v[1], "lead_time_days": v[2],
                           "imported": v[3]} for k, v in cat.PARTS.items()])
    calendar = pd.DataFrame(plant.calendar)
    orders = pd.DataFrame(res["orders"])
    first = ["order_number"] + [c for c in orders.columns if c != "order_number"]
    orders = orders[first]
    usage = pd.DataFrame(res["parts"]).drop(columns=["order_idx"])
    usage["line_cost"] = usage["quantity"] * usage["unit_cost"]
    downtime = pd.DataFrame(res["downtime"]).drop(columns=["order_idx"])
    downtime["clock_hours"] = [hours(b - a) for a, b in zip(downtime["start"], downtime["end"], strict=True)]
    stops = production_stops(plant, res["orders"], res["downtime"], rng)
    pm_log = pd.DataFrame(res["pm_log"])
    asset_shift = asset_shift_table(plant, res["downtime"])
    holidays = pd.DataFrame([{"date": d, "name": n} for d, n in sorted(plant.holidays.items())
                             if plant.start <= d <= plant.end])
    components = pd.DataFrame([{"component_id": k, "component_name_es": v["name_es"], "component_name_en": v["name_en"],
                                "category": v["category"], "specialty": v["specialty"], "weibull_beta": v["beta"]}
                               for k, v in cfg["components"].items()])
    # monthly answer key per machine (months follow the production date: the night shift belongs to its start date)
    month = pd.to_datetime(asset_shift["date"]).dt.to_period("M").dt.to_timestamp()
    asset_month = (asset_shift.assign(month=month).groupby(["asset_id", "month"], as_index=False)
                   [["scheduled_hours", "unplanned_down_hours", "planned_down_hours", "operating_hours"]].sum())
    fails = downtime[downtime["kind"] == "UNPLANNED"].copy()
    fails["month"] = (fails["start"] - pd.Timedelta(hours=6)).dt.to_period("M").dt.to_timestamp()
    n_fail = fails.groupby(["asset_id", "month"]).size().rename("failures").reset_index()
    asset_month = asset_month.merge(n_fail, how="left", on=["asset_id", "month"]).fillna({"failures": 0})
    asset_month["failures"] = asset_month["failures"].astype(int)
    return {"assets": assets, "technicians": technicians, "parts": parts, "calendar": calendar, "work_orders": orders,
            "parts_usage": usage, "downtime": downtime, "production_stops": stops, "pm_log": pm_log,
            "asset_shift": asset_shift, "asset_month": asset_month, "holidays": holidays, "components": components}


# tables kept on disk as the answer key (the rest can be rebuilt from them or equals a raw file)
ANSWER_KEY = ("assets", "technicians", "components", "work_orders", "parts_usage", "downtime", "pm_log", "asset_month")


def write(tables: dict[str, pd.DataFrame], out_dir) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ANSWER_KEY:
        tables[name].to_csv(out_dir / f"{name}.csv", index=False, lineterminator="\n", date_format="%Y-%m-%d %H:%M:%S")
