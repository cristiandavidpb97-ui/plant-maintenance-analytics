"""Extract and load: copies the raw exports into the warehouse exactly as they come (all text).

No cleaning happens here on purpose. Every fix lives in SQL (transform/), where it can be read,
tested and counted. The only things this step adds are the file name and the line number of each row.
"""

from __future__ import annotations

import io
import os
import re
import unicodedata

import pandas as pd

from . import paths

# table in schema `raw` -> (file, pandas options)
RAW_TABLES = {
    "cmms_ordenes_2024": ("ordenes_trabajo_2024.csv", {"sep": ";", "encoding": "latin-1"}),
    "cmms_ordenes_2025": ("ordenes_trabajo_2025.csv", {}),
    "cmms_ordenes_2026": ("ordenes_trabajo_2026.csv", {}),
    "cmms_equipos": ("equipos.xlsx", {}),
    "cmms_tecnicos": ("tecnicos.csv", {}),
    "erp_repuestos": ("repuestos.csv", {}),
    "erp_consumo_repuestos": ("consumo_repuestos.csv", {}),
    "prod_paros": ("paros_produccion.csv", {}),
    "prod_calendario_turnos": ("calendario_turnos.csv", {}),
    "prod_festivos": ("festivos.csv", {}),
}


def snake(name: str) -> str:
    """'N° Orden' -> 'n_orden', 'Paró máquina' -> 'paro_maquina'."""
    text = "".join(c for c in unicodedata.normalize("NFD", str(name)) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def read_raw(table: str, raw_dir=paths.DATA_RAW) -> pd.DataFrame:
    file, opts = RAW_TABLES[table]
    path = raw_dir / file
    if path.suffix == ".xlsx":
        df = pd.read_excel(path, dtype=str)
    else:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, **opts)
    df.columns = [snake(c) for c in df.columns]
    df = df.astype(object).where(df.notna() & df.ne(""), None)        # empty text -> NULL
    df["_archivo"] = file
    df["_fila"] = [str(i) for i in range(2, len(df) + 2)]             # line number in the file (the header is line 1)
    return df


def load_duckdb(db_path=paths.WAREHOUSE, raw_dir=paths.DATA_RAW) -> dict[str, int]:
    import duckdb

    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    con.execute("create schema if not exists raw")
    counts = {}
    for table in RAW_TABLES:
        df = read_raw(table, raw_dir)
        con.register("_df", df)
        cols = ", ".join(f'cast("{c}" as varchar) as "{c}"' for c in df.columns)
        con.execute(f"create or replace table raw.{table} as select {cols} from _df")
        con.unregister("_df")
        counts[table] = len(df)
    con.close()
    return counts


def pg_settings() -> dict:
    return {
        "host": os.environ.get("PMA_PG_HOST", "localhost"),
        "port": int(os.environ.get("PMA_PG_PORT", "5432")),
        "user": os.environ.get("PMA_PG_USER", "pma"),
        "password": os.environ.get("PMA_PG_PASSWORD", "pma"),
        "dbname": os.environ.get("PMA_PG_DB", "pma"),
    }


def load_postgres(raw_dir=paths.DATA_RAW) -> dict[str, int]:
    import psycopg2

    con = psycopg2.connect(**pg_settings())
    counts = {}
    with con, con.cursor() as cur:
        cur.execute("create schema if not exists raw")
        for table in RAW_TABLES:
            df = read_raw(table, raw_dir)
            cols = ", ".join(f'"{c}" text' for c in df.columns)
            cur.execute(f"drop table if exists raw.{table} cascade")
            cur.execute(f"create table raw.{table} ({cols})")
            buf = io.StringIO()
            df.to_csv(buf, index=False)
            buf.seek(0)
            cur.copy_expert(f"copy raw.{table} from stdin with (format csv, header true)", buf)
            counts[table] = len(df)
    con.close()
    return counts


def load(target: str = "duckdb") -> dict[str, int]:
    return load_postgres() if target == "postgres" else load_duckdb()
