"""Discrete simulation of a fictional auto-parts plant.

It produces the *true* history of the plant (assets, work orders, spare parts, production stops).
`dirty.py` then degrades that history into what a CMMS export really looks like.

Model in short
--------------
* Each machine runs during its scheduled shifts. Every component has a Weibull life measured in
  operating hours; a failure renews the component.
* Preventive work removes part of the accumulated "age" of wear-out components, so skipping it
  raises the failure rate some weeks later (imperfect-maintenance model).
* A failure that stops the machine opens an emergency order: response time, repair time, optional
  wait for spare parts, optional external service. Minor defects are fixed later without stopping.
"""

from __future__ import annotations

import bisect
import math
from datetime import date, datetime, time, timedelta

import numpy as np

from . import catalog as cat

SHIFT_HOUR = {"T1": 6, "T2": 14, "T3": 22}
SHIFTS = ("T1", "T2", "T3")
CREWS = ("A", "B", "C")


def hours(td: timedelta) -> float:
    return td.total_seconds() / 3600.0


def production_date(ts: datetime) -> date:
    """The night shift belongs to the date on which it starts (22:00)."""
    return (ts - timedelta(hours=6)).date()


def shift_of(ts: datetime) -> str:
    h = ts.hour
    if 6 <= h < 14:
        return "T1"
    if 14 <= h < 22:
        return "T2"
    return "T3"


def in_shutdown(d: date, cfg: dict) -> bool:
    fm, fd = (int(x) for x in cfg["shutdown"]["from_month_day"].split("-"))
    tm, td_ = (int(x) for x in cfg["shutdown"]["to_month_day"].split("-"))
    return (d.month == fm and d.day >= fd) or (d.month == tm and d.day <= td_)


def colombian_holidays(years) -> dict:
    import holidays as _h

    return {d: name for d, name in _h.Colombia(years=list(years), language="es").items()}


def lognormal(rng, median: float, sigma: float) -> float:
    return float(median * math.exp(sigma * rng.standard_normal()))


class Plant:
    """Holds configuration, calendar, people and price lists shared by all machines."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.start = date.fromisoformat(cfg["period"]["start"])
        self.end = date.fromisoformat(cfg["period"]["end"])
        self.t_end = datetime.combine(self.end, time(23, 59))
        self.holidays = colombian_holidays(range(self.start.year, self.end.year + 2))
        self.rng = np.random.default_rng(cfg["seed"])
        self.calendar = self._build_calendar()
        self.technicians = self._build_technicians()
        self._tech_index = {}
        for t in self.technicians:
            self._tech_index.setdefault((t["crew"], t["specialty"]), []).append(t)
        self.assets = self._build_assets()

    # ------------------------------------------------------------------ calendar
    def _build_calendar(self) -> list[dict]:
        rows = []
        d = self.start
        while d <= self.end:
            shut = in_shutdown(d, self.cfg)
            hol = d in self.holidays
            for area, a in self.cfg["areas"].items():
                for sh in SHIFTS:
                    st = datetime.combine(d, time(SHIFT_HOUR[sh]))
                    rows.append({
                        "area_id": area, "date": d, "shift": sh, "shift_start": st, "shift_end": st + timedelta(hours=8),
                        "scheduled": bool(d.weekday() in a["weekdays"][sh] and not hol and not shut),
                        "is_holiday": hol, "is_shutdown": shut,
                    })
            d += timedelta(days=1)
        return rows

    def windows(self, area: str, active_from: date, active_to: date) -> list[tuple]:
        return [(r["shift_start"], r["shift_end"], r["shift"], r["date"]) for r in self.calendar
                if r["area_id"] == area and r["scheduled"] and active_from <= r["date"] <= active_to]

    def staffed(self, ts: datetime) -> bool:
        """Maintenance crews work Monday to Saturday (production dates), not on Sundays or holidays."""
        pdate = production_date(ts)
        return pdate.weekday() != 6 and pdate not in self.holidays

    def is_overtime(self, ts: datetime) -> bool:
        return not self.staffed(ts)

    def next_working_day(self, d: date) -> date:
        while d.weekday() == 6 or d in self.holidays or in_shutdown(d, self.cfg):
            d += timedelta(days=1)
        return d

    def add_work(self, t: datetime, work_hours: float, works_through: bool) -> datetime:
        """Advance `work_hours` of hands-on work, pausing on unstaffed days unless `works_through`."""
        remaining = work_hours
        guard = 0
        while remaining > 1e-9 and guard < 400:
            guard += 1
            boundary = datetime.combine(production_date(t) + timedelta(days=1), time(6))
            if not works_through and not self.staffed(t):
                t = boundary
                continue
            step = min(hours(boundary - t), remaining)
            t += timedelta(hours=step)
            remaining -= step
        return t

    # ------------------------------------------------------------------ people
    def _build_technicians(self) -> list[dict]:
        rng = np.random.default_rng(self.cfg["seed"] + 1)
        names = set()
        techs = []
        n = 0
        for crew, comp in self.cfg["labour"]["crews"].items():
            for spec, count in comp.items():
                for _ in range(count):
                    while True:
                        name = f"{rng.choice(cat.FIRST_NAMES)} {rng.choice(cat.LAST_NAMES)}"
                        if name not in names:
                            names.add(name)
                            break
                    n += 1
                    techs.append({"technician_id": f"T{n:03d}", "name": name, "specialty": spec, "crew": crew})
        return techs

    def crew_on(self, ts: datetime) -> str:
        """Crews A, B and C rotate weekly through T1, T2 and T3."""
        pdate = production_date(ts)
        week = pdate.isocalendar()[1] + pdate.isocalendar()[0] * 53
        s = SHIFTS.index(shift_of(ts))
        return CREWS[(s - week) % 3]

    def pick_technician(self, rng, ts: datetime, specialty: str) -> tuple[dict, bool]:
        """Returns (technician, is_substitute). Instrument technicians only work T1, Monday to Friday."""
        pdate = production_date(ts)
        pool = []
        if specialty == "INS":
            if shift_of(ts) == "T1" and pdate.weekday() < 5 and pdate not in self.holidays:
                pool = self._tech_index.get(("DAY", "INS"), [])
            if not pool:
                pool = self._tech_index.get((self.crew_on(ts), "ELE"), [])
                return pool[int(rng.integers(len(pool)))], True
        else:
            pool = list(self._tech_index.get((self.crew_on(ts), specialty), []))
            if specialty == "MEC" and shift_of(ts) == "T1" and pdate.weekday() < 5:
                pool += self._tech_index.get(("DAY", "MEC"), [])
        return pool[int(rng.integers(len(pool)))], False

    def labour_rate(self, specialty: str, ts: datetime) -> float:
        base = self.cfg["labour"]["rates_per_hour"][specialty]
        return base * (1 + self.cfg["inflation_per_year"]) ** (ts.year - self.start.year)

    def part_price(self, code: str, ts: datetime) -> float:
        return round(cat.PARTS[code][1] * (1 + self.cfg["inflation_per_year"]) ** (ts.year - self.start.year), -2)

    # ------------------------------------------------------------------ assets
    def _build_assets(self) -> list[dict]:
        rng = np.random.default_rng(self.cfg["seed"] + 2)
        assets = []
        for cls, c in self.cfg["asset_classes"].items():
            for i in range(1, c["count"] + 1):
                year = int(rng.integers(2006, 2023))
                assets.append({
                    "asset_id": f"{cls}-{i:02d}", "asset_name": f"{c['name_es']} {i:02d}", "class_id": cls,
                    "class_name_es": c["name_es"], "class_name_en": c["name_en"], "area_id": c["area"],
                    "line": f"{c['area']}-L{1 + (i - 1) % 2}", "manufacturer": str(rng.choice(cat.MANUFACTURERS[cls])),
                    "model": f"{cls}{int(rng.integers(100, 900))}", "install_date": date(year, int(rng.integers(1, 13)), 1),
                    "retire_date": None, "criticality": c["criticality"][i - 1],
                    "frailty": float(math.exp(self.cfg["calibration"]["asset_frailty_sigma"] * rng.standard_normal())),
                })
        by_id = {a["asset_id"]: a for a in assets}
        # one machine commissioned and one retired inside the period (the model has to cope with both)
        by_id["IN-10"]["install_date"] = date(2025, 2, 3)
        by_id["TR-04"]["retire_date"] = date(2026, 6, 30)
        for a in assets:
            a["downtime_cost_per_hour"] = self.cfg["areas"][a["area_id"]]["downtime_cost_per_hour"][a["criticality"]]
        return assets


class AssetSim:
    """Simulates one machine over the whole period."""

    def __init__(self, plant: Plant, asset: dict, seed):
        self.p = plant
        self.cfg = plant.cfg
        self.a = asset
        self.rng = np.random.default_rng(seed)
        self.cls = self.cfg["asset_classes"][asset["class_id"]]
        self.comp_ids = list(self.cls["components"].keys())
        comp_cfg = self.cfg["components"]
        cal = self.cfg["calibration"]
        age_years = max(0, plant.start.year - asset["install_date"].year)
        base = cal["eta_multiplier"] * asset["frailty"] * max(0.70, 1 - cal["age_penalty_per_year"] * age_years)
        self.eta0 = np.array([self.cls["components"][c][0] for c in self.comp_ids], float) * base
        self.eta = self.eta0.copy()
        self.beta = np.array([comp_cfg[c]["beta"] for c in self.comp_ids], float)
        self.pstop = np.array([self.cls["components"][c][1] for c in self.comp_ids], float)
        self.category = [comp_cfg[c]["category"] for c in self.comp_ids]
        self.wear = self.beta > 1.15
        self.age = self.rng.uniform(0.0, 0.5, len(self.comp_ids)) * self.eta
        self.neglect = 1.0                   # < 1 while preventive work is being skipped (shortens every component life)
        self.rework: dict[int, float] = {}   # component index -> operating hours left until a poor repair fails again
        self.orders: list[dict] = []
        self.parts: list[dict] = []
        self.downtime: list[tuple] = []      # (start, end, kind, order index)
        self.pm_log: list[dict] = []
        self.events: list[tuple] = []        # (start, sequence, payload) kept sorted
        self._seq = 0
        self.active_from = max(plant.start, asset["install_date"])
        self.active_to = min(plant.end, asset["retire_date"] or plant.end)
        self._apply_story_multipliers(initial=True)

    # ------------------------------------------------------------------ helpers
    def _push(self, start: datetime, payload: dict):
        self._seq += 1
        bisect.insort(self.events, (start, self._seq, payload))

    def _apply_story_multipliers(self, initial=False, after=False):
        for s in self.cfg["stories"]["bad_actors"]:
            if s["asset"] != self.a["asset_id"]:
                continue
            mult = s.get("after_multiplier", s["multiplier"]) if after else s["multiplier"]
            for i, c in enumerate(self.category):
                if c == s["category"]:
                    self.eta[i] = self.eta0[i] * mult
            if initial and "until" in s:
                when = datetime.combine(date.fromisoformat(s["until"]), time(8))
                self._push(when, {"kind": "STORY_FIX", "note": s.get("note", "Mejora")})

    def _order(self, **kw) -> int:
        base = {
            "asset_id": self.a["asset_id"], "order_type": None, "plan_code": None, "component_id": None,
            "failure_mode_id": None, "priority": None, "created_at": None, "reported_at": None, "failure_at": None,
            "scheduled_date": None, "started_at": None, "finished_at": None, "status": "CERRADA",
            "machine_stopped": False, "labour_hours": 0.0, "n_technicians": 0, "technician_id": None,
            "specialty": None, "labour_cost": 0.0, "external_cost": 0.0, "wait_parts_hours": 0.0, "shift": None,
            "description": "", "is_overtime": False, "is_substitute": False, "stockout": False,
        }
        base.update(kw)
        self.orders.append(base)
        return len(self.orders) - 1

    def _use_parts(self, idx: int, component: str, when: datetime, scale: float = 1.0):
        for code, prob, qmin, qmax in cat.PARTS_BY_COMPONENT.get(component, []):
            if self.rng.random() < prob * scale:
                qty = int(self.rng.integers(qmin, qmax + 1))
                self.parts.append({"order_idx": idx, "part_code": code, "quantity": qty,
                                   "unit_cost": self.p.part_price(code, when), "issued_at": when})

    def _labour(self, specialty: str, when: datetime, crew: int, work_hours: float, overtime: bool) -> float:
        mult = self.cfg["labour"]["overtime_multiplier"] if overtime else 1.0
        return round(crew * work_hours * self.p.labour_rate(specialty, when) * mult, 0)

    def _describe(self, component: str, mode: str) -> str:
        _, _, symptoms, actions = cat.FAILURE_MODES[mode]
        alias = str(self.rng.choice(cat.COMPONENT_ALIASES[component]))
        return f"{self.rng.choice(symptoms)} {alias}, {self.rng.choice(actions)}"

    def _pick_mode(self, category: str) -> str:
        modes = cat.MODES_BY_CATEGORY[category]
        return str(self.rng.choice(list(modes), p=np.array(list(modes.values())) / sum(modes.values())))

    # ------------------------------------------------------------------ planning
    def plan(self):
        """Creates the preventive plan, the predictive route and the improvement jobs of this machine."""
        p, rng = self.p, self.rng
        comp = self.cfg["pm_compliance"]
        story = self.cfg["stories"]["pm_compliance_drop"]
        s_from, s_to = date.fromisoformat(story["from"]), date.fromisoformat(story["to"])
        for code, interval, dur, stops, eff in self.cls["pm"]:
            dues = []
            if code == "ANUAL":
                for y in range(p.start.year, p.end.year + 1):
                    dues.append(date(y, 12, 27) + timedelta(days=int(rng.integers(0, 4))))
            else:
                d = self.active_from + timedelta(days=int(rng.integers(0, interval)))
                while d <= self.active_to:
                    dues.append(d)
                    d += timedelta(days=interval)
            for due in dues:
                if not (self.active_from <= due <= self.active_to):
                    continue
                if code != "ANUAL" and in_shutdown(due, self.cfg):
                    continue                                   # covered by the annual overhaul
                on_time, skipped = comp["on_time"], comp["skipped"]
                if self.a["area_id"] == story["area"] and s_from <= due <= s_to and code != "ANUAL":
                    on_time, skipped = story["on_time"], story["skipped"]
                u = rng.random()
                tol = comp["tolerance_days"][code]
                created = datetime.combine(max(p.start, due - timedelta(days=7)), time(6))
                if u < skipped and code != "ANUAL":
                    self._order(order_type="PREVENTIVO", plan_code=code, priority=4, created_at=created,
                                scheduled_date=due, status="CANCELADA", description=cat.PM_DESCRIPTIONS[code])
                    self.pm_log.append({"asset_id": self.a["asset_id"], "plan_code": code, "due_date": due,
                                        "executed_date": None, "outcome": "SKIPPED"})
                    self._push(datetime.combine(due, time(9)), {"kind": "PM_SKIP", "code": code})
                    continue
                if u < skipped + on_time or code == "ANUAL":
                    delay = int(rng.integers(0, min(3, tol) + 1))
                else:
                    delay = tol + 1 + int(round(lognormal(rng, *comp["late_days"])))
                exec_day = due + timedelta(days=delay)
                if code == "TRIM":                              # done on Sundays so production does not stop
                    exec_day += timedelta(days=(6 - exec_day.weekday()) % 7)
                    exec_dt = datetime.combine(exec_day, time(7))
                elif code == "ANUAL":
                    exec_dt = datetime.combine(exec_day, time(7))
                else:
                    exec_day = p.next_working_day(exec_day)
                    exec_dt = datetime.combine(exec_day, time(7 if code == "MENS" else 9))
                if exec_dt > p.t_end:
                    self._order(order_type="PREVENTIVO", plan_code=code, priority=4, created_at=created,
                                scheduled_date=due, status="ABIERTA", description=cat.PM_DESCRIPTIONS[code])
                    self.pm_log.append({"asset_id": self.a["asset_id"], "plan_code": code, "due_date": due,
                                        "executed_date": None, "outcome": "PENDING"})
                    continue
                self._push(exec_dt, {"kind": "PM", "code": code, "hours": dur, "stops": bool(stops), "eff": eff,
                                     "due": due, "created": created})
        if self.a["criticality"] in ("A", "B"):
            pr = self.cfg["predictive"]
            d = self.active_from + timedelta(days=int(rng.integers(0, pr["interval_days"])))
            while d <= self.active_to:
                day = p.next_working_day(d)
                if day <= self.active_to:
                    self._push(datetime.combine(day, time(10)), {"kind": "ROUTE"})
                d += timedelta(days=pr["interval_days"])

    def add_improvement(self, when: datetime, done: bool):
        self._push(when, {"kind": "IMPROVE", "done": done})

    # ------------------------------------------------------------------ planned events
    def _process_event(self, when: datetime, ev: dict, down_until: datetime | None) -> datetime | None:
        p, rng = self.p, self.rng
        start = max(when, down_until) if down_until else when
        kind = ev["kind"]
        if kind == "PM_SKIP":                                      # dirt, loose connections, low oil: everything fails sooner
            pen = self.cfg["pm_compliance"]["skip_life_penalty"]
            self.neglect = max(pen["floor"], self.neglect * (1.0 - pen[ev["code"]]))
            return down_until
        if kind == "STORY_FIX":
            self._apply_story_multipliers(after=True)
            idx = self._order(order_type="MEJORA", priority=3, created_at=when - timedelta(days=30), scheduled_date=when.date(),
                              started_at=when, finished_at=when + timedelta(hours=10), labour_hours=20.0, n_technicians=2,
                              specialty="MEC", description=ev["note"] + " (mejora para eliminar fallas recurrentes)",
                              external_cost=round(lognormal(rng, 6_500_000, 0.2), -3), is_overtime=p.is_overtime(when))
            tech, _ = p.pick_technician(rng, datetime.combine(p.next_working_day(when.date()), time(8)), "MEC")
            self.orders[idx]["technician_id"] = tech["technician_id"]
            self.orders[idx]["labour_cost"] = self._labour("MEC", when, 2, 10.0, p.is_overtime(when))
            self.orders[idx]["shift"] = shift_of(when)
            return down_until
        if kind == "IMPROVE":
            created = max(when - timedelta(days=int(rng.integers(10, 60))), datetime.combine(p.start, time(8)))
            desc = str(rng.choice(cat.IMPROVEMENT_DESCRIPTIONS))
            if not ev["done"]:
                self._order(order_type="MEJORA", priority=4, created_at=created, scheduled_date=None, status="ABIERTA",
                            description=desc)
                return down_until
            dur = lognormal(rng, 8.0, 0.4)
            idx = self._order(order_type="MEJORA", priority=4, created_at=created, scheduled_date=when.date(), started_at=when,
                              finished_at=when + timedelta(hours=dur), labour_hours=round(2 * dur, 2), n_technicians=2,
                              specialty="MEC", description=desc, external_cost=round(lognormal(rng, 2_500_000, 0.8), -3),
                              is_overtime=p.is_overtime(when), shift=shift_of(when))
            self.orders[idx]["labour_cost"] = self._labour("MEC", when, 2, dur, p.is_overtime(when))
            tech, _ = p.pick_technician(rng, datetime.combine(p.next_working_day(when.date()), time(8)), "MEC")
            self.orders[idx]["technician_id"] = tech["technician_id"]
            return down_until
        if kind == "ROUTE":
            pr = self.cfg["predictive"]
            tech, _ = p.pick_technician(rng, start, "MEC")
            self._order(order_type="PREDICTIVO", plan_code="RUTA", priority=4, created_at=start - timedelta(days=3),
                        scheduled_date=when.date(), started_at=start, finished_at=start + timedelta(hours=pr["hours"]),
                        labour_hours=pr["hours"], n_technicians=1, technician_id=tech["technician_id"], specialty="MEC",
                        labour_cost=self._labour("MEC", start, 1, pr["hours"], False), shift=shift_of(start),
                        description="Ruta de monitoreo de condición: vibraciones, termografía y análisis de aceite")
            ratio = self.age / self.eta
            cands = [i for i, c in enumerate(self.category)
                     if c in pr["categories"] and self.wear[i] and ratio[i] > pr["age_threshold"]]
            for i in cands:
                if rng.random() < pr["detect_probability"]:
                    day = p.next_working_day(start.date() + timedelta(days=int(rng.integers(5, 13))))
                    self._push(datetime.combine(day, time(7)), {"kind": "PLANNED_FIX", "comp": i, "found": start})
                    break
            return down_until
        if kind == "PLANNED_FIX":
            i = ev["comp"]
            comp_id = self.comp_ids[i]
            ccfg = self.cfg["components"][comp_id]
            dur = lognormal(rng, ccfg["repair"][0] * 0.85, ccfg["repair"][1] * 0.6)
            stops = rng.random() < self.pstop[i]
            tech, sub = p.pick_technician(rng, start, ccfg["specialty"])
            finish = p.add_work(start, dur, True)
            mode = "DESG" if ccfg["category"] in ("MEC", "HID") else self._pick_mode(ccfg["category"])
            idx = self._order(order_type="CORRECTIVO_PROGRAMADO", component_id=comp_id, failure_mode_id=mode, priority=3,
                              created_at=ev["found"], reported_at=ev["found"], scheduled_date=when.date(), started_at=start,
                              finished_at=finish, machine_stopped=bool(stops), labour_hours=round(ccfg["crew"] * dur, 2),
                              n_technicians=ccfg["crew"], technician_id=tech["technician_id"], specialty=tech["specialty"],
                              labour_cost=self._labour(tech["specialty"], start, ccfg["crew"], dur, False),
                              shift=shift_of(start), is_substitute=sub,
                              description="Hallazgo de ruta predictiva: " + self._describe(comp_id, mode))
            self._use_parts(idx, comp_id, start)
            self.age[i] = 0.0
            if stops:
                self.downtime.append((start, finish, "PLANNED", idx))
                return max(finish, down_until) if down_until else finish
            return down_until
        if kind == "PM":
            code = ev["code"]
            dur = lognormal(rng, ev["hours"], 0.25)
            crew = {"INSP": 1, "MENS": 2, "TRIM": 2, "ANUAL": 4}[code]
            overtime = p.is_overtime(start) and code != "ANUAL"
            finish = start + timedelta(hours=dur)
            tech, _ = p.pick_technician(rng, datetime.combine(p.next_working_day(start.date()), time(8)), "MEC")
            idx = self._order(order_type="PREVENTIVO", plan_code=code, priority=4, created_at=ev["created"],
                              scheduled_date=ev["due"], started_at=start, finished_at=finish, machine_stopped=ev["stops"],
                              labour_hours=round(crew * dur, 2), n_technicians=crew, technician_id=tech["technician_id"],
                              specialty="MEC", labour_cost=self._labour("MEC", start, crew, dur, overtime), shift=shift_of(start),
                              description=cat.PM_DESCRIPTIONS[code], is_overtime=overtime)
            kit = {"INSP": 0.0, "MENS": 0.5, "TRIM": 0.9, "ANUAL": 1.0}[code]
            if rng.random() < kit:
                self.parts.append({"order_idx": idx, "part_code": "PMK-0001", "quantity": 2 if code == "ANUAL" else 1,
                                   "unit_cost": p.part_price("PMK-0001", start), "issued_at": start})
            if code == "INSP" and rng.random() < 0.4:
                self.parts.append({"order_idx": idx, "part_code": "LUB-9002", "quantity": int(rng.integers(1, 3)),
                                   "unit_cost": p.part_price("LUB-9002", start), "issued_at": start})
            self.age[self.wear] *= (1.0 - ev["eff"])
            if code != "INSP":
                self.neglect = 1.0                                  # the machine is back to its normal condition
            tol = self.cfg["pm_compliance"]["tolerance_days"][code]
            self.pm_log.append({"asset_id": self.a["asset_id"], "plan_code": code, "due_date": ev["due"],
                                "executed_date": start.date(),
                                "outcome": "ON_TIME" if (start.date() - ev["due"]).days <= tol else "LATE"})
            if ev["stops"]:
                self.downtime.append((start, finish, "PLANNED", idx))
                return max(finish, down_until) if down_until else finish
            return down_until
        raise ValueError(kind)

    # ------------------------------------------------------------------ failures
    def _failure(self, i: int, t_fail: datetime) -> datetime | None:
        """Creates the corrective order of a failure. Returns the time the machine is back, or None if it never stopped."""
        p, rng, cfg = self.p, self.rng, self.cfg
        comp_id = self.comp_ids[i]
        ccfg = cfg["components"][comp_id]
        mode = self._pick_mode(ccfg["category"])
        stops = rng.random() < self.pstop[i]
        night = cfg["stories"]["night_shift"]
        if not stops:
            reported = t_fail + timedelta(minutes=float(rng.uniform(10, 240)))
            if reported > p.t_end:
                return None                                       # noticed after the export: not in the data
            prio = 3 if rng.random() < 0.7 else 4
            still_open = rng.random() < cfg["open_backlog"]["minor_corrective_open_share"]
            delay = lognormal(rng, *cfg["calibration"]["nonstop_repair_delay_hours"])
            start = reported + timedelta(hours=delay)
            if start.hour >= 22 or start.hour < 6:
                start = datetime.combine(production_date(start) + timedelta(days=1), time(7))
            if not p.staffed(start):
                start = datetime.combine(p.next_working_day(start.date() + timedelta(days=1)), time(7))
            dur = lognormal(rng, ccfg["repair"][0] * 0.7, ccfg["repair"][1])
            finish = p.add_work(start, dur, False)
            if still_open or start > p.t_end:
                self._order(order_type="CORRECTIVO", component_id=comp_id, failure_mode_id=mode, priority=prio,
                            created_at=reported, reported_at=reported, failure_at=t_fail, status="ABIERTA",
                            shift=shift_of(reported), description=self._describe(comp_id, mode))
                return None
            tech, sub = p.pick_technician(rng, start, ccfg["specialty"])
            idx = self._order(order_type="CORRECTIVO", component_id=comp_id, failure_mode_id=mode, priority=prio,
                              created_at=reported, reported_at=reported, failure_at=t_fail, started_at=start,
                              finished_at=finish if finish <= p.t_end else None,
                              status="CERRADA" if finish <= p.t_end else "ABIERTA",
                              labour_hours=round(ccfg["crew"] * dur, 2) if finish <= p.t_end else 0.0,
                              n_technicians=ccfg["crew"], technician_id=tech["technician_id"], specialty=tech["specialty"],
                              labour_cost=self._labour(tech["specialty"], start, ccfg["crew"], dur, False) if finish <= p.t_end else 0.0,
                              shift=shift_of(reported), is_substitute=sub, description=self._describe(comp_id, mode))
            self._use_parts(idx, comp_id, start, scale=0.8)
            return None

        # ---- failure that stops the machine
        reported = min(t_fail + timedelta(minutes=float(rng.uniform(1, 6))), p.t_end)
        prio = 1 if self.a["criticality"] == "A" else 2
        works_through = self.a["criticality"] == "A"
        is_night = shift_of(reported) == "T3"
        resp = lognormal(rng, *cfg["response"][f"P{prio}"]) * (night["response_multiplier"] if is_night else 1.0)
        start = reported + timedelta(minutes=resp)
        if not works_through and not p.staffed(start):
            start = datetime.combine(p.next_working_day(production_date(start) + timedelta(days=1)), time(6, 20))
        tech, sub = p.pick_technician(rng, start, ccfg["specialty"])
        dur = lognormal(rng, *ccfg["repair"]) * (night["repair_multiplier"] if is_night else 1.0)
        if sub:
            if rng.random() < 0.35:                               # wait for the instrument technician of the day shift
                nxt = p.next_working_day(production_date(start) + timedelta(days=1))
                while nxt.weekday() >= 5:
                    nxt = p.next_working_day(nxt + timedelta(days=1))
                start = max(start, datetime.combine(nxt, time(6, 30)))
                tech, sub = p.pick_technician(rng, start, "INS")
            else:
                dur *= 1.4
        st = cfg["stories"]["stockout"]
        p_out = cfg["stock"]["base_stockout_probability"]
        if ccfg["category"] == st["category"] and date.fromisoformat(st["from"]) <= t_fail.date() <= date.fromisoformat(st["to"]):
            p_out = st["probability"]
        wait = 0.0
        stockout = rng.random() < p_out
        if stockout:
            if rng.random() < cfg["stock"]["import_probability"]:
                wait = lognormal(rng, *cfg["stock"]["import_wait_hours"])
            else:
                wait = lognormal(rng, *cfg["stock"]["local_wait_hours"])
        external = 0.0
        if rng.random() < cfg["external_service"]["probability"]:
            external = round(lognormal(rng, *cfg["external_service"]["cost"]), -3)
            dur *= 1.2
        finish = p.add_work(start + timedelta(hours=wait), dur, works_through)
        overtime = p.is_overtime(start) or p.is_overtime(finish)
        closed = finish <= p.t_end
        idx = self._order(order_type="CORRECTIVO_EMERGENCIA", component_id=comp_id, failure_mode_id=mode, priority=prio,
                          created_at=reported, reported_at=reported, failure_at=t_fail,
                          started_at=start if start <= p.t_end else None, finished_at=finish if closed else None,
                          status="CERRADA" if closed else ("EN_ESPERA_REPUESTO" if stockout else "ABIERTA"),
                          machine_stopped=True, labour_hours=round(ccfg["crew"] * dur, 2) if closed else 0.0,
                          n_technicians=ccfg["crew"], technician_id=tech["technician_id"], specialty=tech["specialty"],
                          labour_cost=self._labour(tech["specialty"], start, ccfg["crew"], dur, overtime) if closed else 0.0,
                          external_cost=external if closed else 0.0, wait_parts_hours=round(wait, 2), shift=shift_of(reported),
                          description=self._describe(comp_id, mode), is_overtime=overtime, is_substitute=sub,
                          stockout=stockout)
        if start <= p.t_end and not (stockout and not closed):     # labour and costs are booked when the order is closed
            self._use_parts(idx, comp_id, start)
        self.downtime.append((t_fail, min(finish, p.t_end), "UNPLANNED", idx))
        return finish

    # ------------------------------------------------------------------ main loop
    def run(self):
        p, rng = self.p, self.rng
        n = len(self.comp_ids)
        down_until: datetime | None = None
        for ws, we, _shift, _d in p.windows(self.a["area_id"], self.active_from, self.active_to):
            if ws >= p.t_end:
                break
            we = min(we, p.t_end)                                 # nothing happens after the export date
            while self.events and self.events[0][0] <= ws:
                when, _, ev = self.events.pop(0)
                down_until = self._process_event(when, ev, down_until)
            t = ws
            if down_until is not None:
                if down_until >= we:
                    continue
                if down_until > t:
                    t = down_until
            while t < we:
                if self.events and self.events[0][0] <= t:
                    when, _, ev = self.events.pop(0)
                    back = self._process_event(when, ev, t)       # the job starts now: the machine is available at t
                    if back is not None and back > t:
                        down_until = back
                        t = back
                    continue
                seg_end = min(we, self.events[0][0]) if self.events else we
                h = hours(seg_end - t)
                if h <= 0:
                    t = seg_end
                    continue
                eta = self.eta * self.neglect
                r0 = (self.age / eta) ** self.beta
                inc = ((self.age + h) / eta) ** self.beta - r0
                prob = 1.0 - np.exp(-inc)
                fails = rng.random(n) < prob
                i, xi = None, None
                if fails.any():
                    delta = -np.log(1.0 - rng.random(n) * prob)
                    x = eta * (r0 + delta) ** (1.0 / self.beta) - self.age
                    x[~fails] = np.inf
                    i = int(np.argmin(x))
                    xi = float(min(max(x[i], 0.0), h))
                if self.rework:                                    # a poor repair that is about to fail again
                    j, xr = min(self.rework.items(), key=lambda kv: kv[1])
                    if xr <= h and (xi is None or xr < xi):
                        i, xi = j, max(xr, 0.0)
                if xi is None:
                    self.age += h
                    for k in self.rework:
                        self.rework[k] -= h
                    t = seg_end
                    continue
                self.age += xi
                for k in self.rework:
                    self.rework[k] -= xi
                t_fail = t + timedelta(hours=xi)
                back = self._failure(i, t_fail)
                self.age[i] = 0.0
                self.rework.pop(i, None)
                poor = self.cfg["stories"]["poor_repairs"]
                if self.comp_ids[i] == poor["component"] and rng.random() < poor["probability"]:
                    self.rework[i] = float(rng.uniform(*poor["hours_to_repeat"]))
                if back is None:
                    t = t_fail if xi > 1e-6 else t_fail + timedelta(minutes=1)
                else:
                    down_until = back
                    t = back
        while self.events:                                        # planned work after the last production shift
            when, _, ev = self.events.pop(0)
            if when <= p.t_end:
                down_until = self._process_event(when, ev, down_until)
        return self


def simulate(cfg: dict) -> dict:
    """Runs the whole plant. Returns plain lists of dicts (the 'truth')."""
    plant = Plant(cfg)
    seeds = np.random.SeedSequence(cfg["seed"]).spawn(len(plant.assets))
    sims = [AssetSim(plant, a, s) for a, s in zip(plant.assets, seeds, strict=True)]
    for s in sims:
        s.plan()
    # improvement projects spread over the plant
    rng = np.random.default_rng(cfg["seed"] + 3)
    years = (plant.end - plant.start).days / 365.25
    for _ in range(int(cfg["improvements_per_year"] * years)):
        s = sims[int(rng.integers(len(sims)))]
        day = plant.start + timedelta(days=int(rng.integers(30, (plant.end - plant.start).days)))
        day += timedelta(days=(6 - day.weekday()) % 7)             # executed on Sundays
        if s.active_from <= day <= s.active_to:
            s.add_improvement(datetime.combine(day, time(8)), done=rng.random() > cfg["open_backlog"]["improvement_open_share"])
    for s in sims:
        s.run()

    orders, parts, downtime, pm_log = [], [], [], []
    for s in sims:
        offset = len(orders)
        orders.extend(s.orders)
        for pt in s.parts:
            parts.append({**pt, "order_idx": pt["order_idx"] + offset})
        for (a, b, kind, idx) in s.downtime:
            downtime.append({"asset_id": s.a["asset_id"], "start": a, "end": b, "kind": kind, "order_idx": idx + offset})
        pm_log.extend(s.pm_log)

    # order numbers follow the creation date, as in a real CMMS
    order_of = sorted(range(len(orders)), key=lambda k: (orders[k]["created_at"], k))
    counters: dict[int, int] = {}
    for k in order_of:
        y = orders[k]["created_at"].year
        counters[y] = counters.get(y, 0) + 1
        orders[k]["order_number"] = f"OT-{y}-{counters[y]:06d}"
    for pt in parts:
        pt["order_number"] = orders[pt["order_idx"]]["order_number"]
    for dt_ in downtime:
        dt_["order_number"] = orders[dt_["order_idx"]]["order_number"]
    orders = [orders[k] for k in order_of]
    return {"plant": plant, "orders": orders, "parts": parts, "downtime": downtime, "pm_log": pm_log}
