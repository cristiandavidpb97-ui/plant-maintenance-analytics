"""The same dbt project on PostgreSQL gives the same numbers as on DuckDB.

Skipped unless PMA_TEST_POSTGRES=1 and a PostgreSQL server is reachable with the PMA_PG_* settings:

    PMA_TEST_POSTGRES=1 PMA_PG_PORT=5432 pytest tests/test_postgres_parity.py
"""

import os

import pandas as pd
import pytest

from pma import paths

pytestmark = pytest.mark.skipif(os.environ.get("PMA_TEST_POSTGRES") != "1", reason="set PMA_TEST_POSTGRES=1 to compare with PostgreSQL")


@pytest.fixture(scope="module")
def postgres_built(built) -> bool:
    from pma import load, warehouse

    load.load("postgres")
    assert warehouse.run_dbt("build", target="postgres")
    return True


@pytest.mark.parametrize("path", sorted(paths.SQL_ANALYSIS.glob("*.sql")), ids=lambda p: p.name[:2])
def test_query_gives_the_same_result(postgres_built, path):
    from pma import warehouse

    sql = path.read_text(encoding="utf-8")
    duck, pg = warehouse.query(sql, "duckdb"), warehouse.query(sql, "postgres")
    assert duck.shape == pg.shape
    for column in duck.columns:
        a, b = duck[column], pg[column]
        if pd.api.types.is_numeric_dtype(a):
            assert (a.astype(float) - b.astype(float)).abs().fillna(0).max() < 0.051, column
        elif pd.api.types.is_datetime64_any_dtype(a) or pd.api.types.is_datetime64_any_dtype(b):
            assert (pd.to_datetime(a).values == pd.to_datetime(b).values).all(), column
        else:
            assert (a.astype(str).values == b.astype(str).values).all(), column
