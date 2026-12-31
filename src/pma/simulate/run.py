"""Generates the fictional plant: truth tables, raw exports and mapping seeds."""

from __future__ import annotations

from .. import paths
from . import dirty, seeds, truth
from .engine import simulate


def generate(cfg: dict | None = None, raw_dir=paths.DATA_RAW, truth_dir=paths.DATA_TRUTH, seeds_dir=paths.SEEDS) -> dict:
    cfg = cfg or paths.load_config()
    res = simulate(cfg)
    tables = truth.build(res)
    truth.write(tables, truth_dir)
    log = dirty.write(cfg, tables, raw_dir, seeds_dir)
    seeds.write_reference(cfg, seeds_dir)
    log.to_csv(truth_dir / "injected_errors.csv", index=False, lineterminator="\n")
    return {"tables": tables, "injected": log}
