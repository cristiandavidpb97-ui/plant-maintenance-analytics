"""Shared fixtures. Tests that need the warehouse build it once (about 20 seconds) if it is not there."""

from __future__ import annotations

import pandas as pd
import pytest

from pma import paths


@pytest.fixture(scope="session")
def built() -> bool:
    """The DuckDB warehouse, the exports, the query results and the validation tables exist."""
    needed = [paths.WAREHOUSE, paths.EXPORTS / "fct_work_orders.csv", paths.OUTPUTS / "queries" / "01_plant_kpis_by_month.csv",
              paths.OUTPUTS / "validation" / "plant_kpis_naive_clean_true.csv", paths.ROOT / "powerbi" / "valores_esperados.csv"]
    if not all(p.exists() for p in needed):
        from pma.cli import run_step

        for step in ("load", "build", "export", "queries", "validate", "powerbi"):
            run_step(step, "duckdb")
    return True


@pytest.fixture(scope="session")
def truth() -> dict:
    from pma import validate

    return validate.load_truth()


@pytest.fixture(scope="session")
def query_results(built) -> dict[str, pd.DataFrame]:
    return {p.name[:2]: pd.read_csv(p) for p in sorted((paths.OUTPUTS / "queries").glob("*.csv"))}


@pytest.fixture(scope="session")
def validation(built) -> dict:
    from pma import validate

    return validate.run()
