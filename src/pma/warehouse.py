"""Access to the warehouse (DuckDB file by default, PostgreSQL on request) and to dbt."""

from __future__ import annotations

import os
import warnings

import pandas as pd

from . import paths


def connect(target: str = "duckdb", read_only: bool = True):
    if target == "postgres":
        import psycopg2

        from .load import pg_settings

        return psycopg2.connect(**pg_settings())
    import duckdb

    con = duckdb.connect(str(paths.WAREHOUSE), read_only=read_only)
    con.execute("set threads = 1")       # one thread: floating-point sums come out identical on every run
    return con


def query(sql: str, target: str = "duckdb") -> pd.DataFrame:
    """Runs a query and returns a DataFrame with plain float columns (no Decimal objects)."""
    con = connect(target)
    try:
        if target == "postgres":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                df = pd.read_sql(sql, con)
        else:
            df = con.execute(sql).df()
    finally:
        con.close()
    for col in df.columns:
        if df[col].dtype == object and len(df) and df[col].map(lambda v: hasattr(v, "as_tuple")).any():
            df[col] = df[col].astype(float)
    return df


def table(name: str, schema: str = "marts", target: str = "duckdb") -> pd.DataFrame:
    return query(f"select * from {schema}.{name}", target)


def run_dbt(*args: str, target: str = "duckdb") -> bool:
    """Runs a dbt command on the project in transform/. Returns True when every node succeeded.

    dbt runs in its own process: inside this one it would keep the DuckDB file open and block the next steps.
    """
    import subprocess
    import sys

    env = {**os.environ, "PMA_DUCKDB_PATH": os.environ.get("PMA_DUCKDB_PATH", str(paths.WAREHOUSE))}
    cmd = [sys.executable, "-c", "from dbt.cli.main import cli; cli()", *args,
           "--project-dir", str(paths.TRANSFORM), "--profiles-dir", str(paths.TRANSFORM), "--target", target]
    return subprocess.run(cmd, env=env, check=False).returncode == 0


def write_build_info(target: str = "duckdb") -> dict:
    """Counts what dbt built (from its manifest) so the app and the docs never quote a stale number."""
    import csv
    import json

    manifest = json.loads((paths.TRANSFORM / "target" / "manifest.json").read_text(encoding="utf-8"))
    kinds = [node["resource_type"] for node in manifest["nodes"].values()]
    models = [node for node in manifest["nodes"].values() if node["resource_type"] == "model"]
    with open(paths.SEEDS / "ref_dq_rules.csv", encoding="utf-8") as f:
        rules = sum(1 for _ in csv.DictReader(f))
    info = {
        "models": kinds.count("model"), "tests": kinds.count("test"), "seeds": kinds.count("seed"), "sources": len(manifest["sources"]),
        "staging_models": sum(1 for m in models if "staging" in m["fqn"]), "intermediate_models": sum(1 for m in models if "intermediate" in m["fqn"]),
        "dimensions": sum(1 for m in models if m["name"].startswith("dim_")), "facts": sum(1 for m in models if m["name"].startswith("fct_")),
        "rules": rules, "dbt_version": manifest["metadata"]["dbt_version"], "adapter": manifest["metadata"]["adapter_type"],
    }
    paths.EXPORTS.mkdir(parents=True, exist_ok=True)
    (paths.EXPORTS / "build_info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8", newline="\n")
    return info
