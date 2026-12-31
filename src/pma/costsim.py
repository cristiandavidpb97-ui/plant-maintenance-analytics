"""Cost simulator: what is a reliability improvement worth?

It answers the question a maintenance manager is asked before any investment: "if we fix this, how much
do we save and when do we get the money back?". The baseline comes from the reporting tables; the scenario
is a pair of percentages (fewer breakdowns, shorter stops) plus the money it takes.

All money is in COP. Savings are estimates, not accounting: a stopped hour is valued with the downtime cost
of each machine and `lost_share` says how much of that time is production really lost (the rest is recovered
with stock or overtime).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd


@dataclass(frozen=True)
class Baseline:
    """Yearly averages of the chosen machines and components over the period of the data."""

    years: float
    failures_per_year: float
    downtime_hours_per_year: float      # scheduled production hours lost to breakdowns
    downtime_cost_per_year: float       # those hours valued with the downtime cost of each machine
    repair_cost_per_year: float         # labour, parts and external services of the corrective work

    @property
    def cost_per_downtime_hour(self) -> float:
        return self.downtime_cost_per_year / self.downtime_hours_per_year if self.downtime_hours_per_year else 0.0

    @property
    def hours_per_failure(self) -> float:
        return self.downtime_hours_per_year / self.failures_per_year if self.failures_per_year else 0.0

    @property
    def repair_cost_per_failure(self) -> float:
        return self.repair_cost_per_year / self.failures_per_year if self.failures_per_year else 0.0


@dataclass(frozen=True)
class Scenario:
    failure_reduction: float = 0.0      # share of breakdowns avoided (0 to 1)
    downtime_reduction: float = 0.0     # how much shorter each remaining stop gets (0 to 1)
    lost_share: float = 1.0             # share of stopped hours that is production really lost (0 to 1)
    investment: float = 0.0             # one-off cost today
    annual_cost: float = 0.0            # extra cost every year (people, stock, service contracts)
    horizon_years: int = 3
    discount_rate: float = 0.12         # yearly, effective

    def __post_init__(self):
        for name in ("failure_reduction", "downtime_reduction", "lost_share"):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1, got {value}")
        if self.horizon_years < 1:
            raise ValueError("horizon_years must be at least 1")
        if self.discount_rate <= -1:
            raise ValueError("discount_rate must be greater than -1")


def period_years(asset_month: pd.DataFrame) -> float:
    """Length of the data in years, from the months with scheduled production."""
    months = asset_month.loc[asset_month["scheduled_hours"] > 0, "month_start"].nunique()
    return months / 12.0


def baseline(asset_component: pd.DataFrame, years: float, assets=None, components=None) -> Baseline:
    """Baseline of a scope. `asset_component` is the table kpi_asset_component; None means "all"."""
    df = asset_component[asset_component["asset_id"] != "DESCONOCIDO"]
    if assets is not None:
        df = df[df["asset_id"].isin(list(assets))]
    if components is not None:
        df = df[df["component_id"].isin(list(components))]
    if years <= 0:
        raise ValueError("years must be positive")
    return Baseline(
        years=years,
        failures_per_year=float(df["failures"].sum()) / years,
        downtime_hours_per_year=float(df["unplanned_downtime_hours"].sum()) / years,
        downtime_cost_per_year=float(df["downtime_cost"].sum()) / years,
        repair_cost_per_year=float(df["maintenance_cost"].sum()) / years,
    )


def evaluate(base: Baseline, sc: Scenario) -> dict:
    """Yearly savings, net present value, payback and return of a scenario."""
    failures_after = base.failures_per_year * (1 - sc.failure_reduction)
    hours_after = base.downtime_hours_per_year * (1 - sc.failure_reduction) * (1 - sc.downtime_reduction)
    hours_saved = base.downtime_hours_per_year - hours_after
    downtime_saving = hours_saved * base.cost_per_downtime_hour * sc.lost_share
    repair_saving = base.repair_cost_per_year * sc.failure_reduction
    gross_saving = downtime_saving + repair_saving
    net_saving = gross_saving - sc.annual_cost
    flows = [-sc.investment] + [net_saving] * sc.horizon_years
    npv = sum(f / (1 + sc.discount_rate) ** t for t, f in enumerate(flows))
    if net_saving <= 0:
        payback_months = None
    else:
        payback_months = 12.0 * sc.investment / net_saving
    total_net = net_saving * sc.horizon_years - sc.investment
    return {
        "failures_before": base.failures_per_year, "failures_after": failures_after,
        "downtime_hours_before": base.downtime_hours_per_year, "downtime_hours_after": hours_after,
        "downtime_hours_saved": hours_saved, "downtime_saving": downtime_saving, "repair_saving": repair_saving,
        "gross_saving": gross_saving, "annual_cost": sc.annual_cost, "net_saving": net_saving,
        "investment": sc.investment, "npv": npv, "payback_months": payback_months,
        "roi_pct": 100.0 * total_net / sc.investment if sc.investment > 0 else None,
        "cash_flows": flows,
    }


def cash_flow_table(result: dict, discount_rate: float) -> pd.DataFrame:
    rows, cumulative = [], 0.0
    for year, flow in enumerate(result["cash_flows"]):
        discounted = flow / (1 + discount_rate) ** year
        cumulative += discounted
        rows.append({"year": year, "cash_flow": flow, "discounted": discounted, "cumulative_discounted": cumulative})
    return pd.DataFrame(rows)


def sensitivity(base: Baseline, sc: Scenario, failure_reductions, downtime_reductions) -> pd.DataFrame:
    """NPV for a grid of failure and downtime reductions (rows = failure reduction, columns = downtime reduction)."""
    data = {}
    for dr in downtime_reductions:
        column = []
        for fr in failure_reductions:
            trial = Scenario(**{**asdict(sc), "failure_reduction": fr, "downtime_reduction": dr})
            column.append(evaluate(base, trial)["npv"])
        data[dr] = column
    return pd.DataFrame(data, index=list(failure_reductions))


def break_even_failure_reduction(base: Baseline, sc: Scenario, tolerance: float = 1e-4) -> float | None:
    """Smallest share of breakdowns that must be avoided for the NPV to be zero (None if even 100 % is not enough)."""
    def npv_at(fr: float) -> float:
        return evaluate(base, Scenario(**{**asdict(sc), "failure_reduction": fr}))["npv"]

    if npv_at(1.0) < 0:
        return None
    if npv_at(0.0) >= 0:
        return 0.0
    low, high = 0.0, 1.0
    while high - low > tolerance:
        mid = (low + high) / 2
        if npv_at(mid) >= 0:
            high = mid
        else:
            low = mid
    return high


# Ready-made cases built on the findings of the analysis (docs/HALLAZGOS.md). The percentages are judgement
# calls written down so they can be argued with; the baseline always comes from the data.
PRESETS = {
    "mangueras": {
        "title": "Mangueras hidráulicas: prensadora certificada y control de ensamble",
        "why": "Las fallas de mangueras se repiten a los pocos días de reparadas. Eliminar las repeticiones evita cerca de un tercio de esas fallas.",
        "components": ["HID_MANG"], "class_ids": None, "area_ids": None,
        "scenario": {"failure_reduction": 0.30, "downtime_reduction": 0.0, "investment": 85_000_000, "annual_cost": 6_000_000},
    },
    "repuestos_hidraulicos": {
        "title": "Stock de seguridad de repuestos hidráulicos de entrega lenta",
        "why": "Hubo meses en que una de cada cinco reparaciones hidráulicas esperó más de 8 horas por repuestos.",
        "components": ["HID_BOMBA", "HID_SELLOS", "HID_VALV", "HID_MANG"], "class_ids": None, "area_ids": None,
        "scenario": {"failure_reduction": 0.0, "downtime_reduction": 0.15, "investment": 60_000_000, "annual_cost": 12_000_000},
    },
    "preventivo_inyeccion": {
        "title": "Inyección: sostener el cumplimiento del preventivo",
        "why": "Cuando el cumplimiento del preventivo cayó, las fallas subieron más de un tercio durante cinco meses.",
        "components": None, "class_ids": ["IN"], "area_ids": None,
        "scenario": {"failure_reduction": 0.08, "downtime_reduction": 0.0, "investment": 0, "annual_cost": 96_000_000},
    },
    "instrumentista": {
        "title": "Instrumentista en los turnos de tarde y noche",
        "why": "Los instrumentistas solo trabajan en la mañana: una falla de instrumentación en la tarde o en la noche pierde casi el doble de horas.",
        "components": ["CTL_PLC", "CTL_SENS", "CTL_HMI", "CTL_SERVO", "TER_QUEM"], "class_ids": None, "area_ids": None,
        "scenario": {"failure_reduction": 0.0, "downtime_reduction": 0.30, "investment": 0, "annual_cost": 190_000_000},
    },
}
