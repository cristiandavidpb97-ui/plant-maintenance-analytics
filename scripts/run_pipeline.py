"""Runs the whole project from the raw files to the report.

    python scripts/run_pipeline.py                # load, build, export, queries, validate, figures, report, docs
    python scripts/run_pipeline.py --simulate     # regenerate the fictional plant first (after editing config/plant.yaml)
    python scripts/run_pipeline.py --target postgres
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pma.cli import main  # noqa: E402

if __name__ == "__main__":
    main(["all", *sys.argv[1:]])
