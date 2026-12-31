"""Writes the Power BI project powerbi/mantenimiento_planta.pbip from the kit and checks it (powerbi/GUIA_POWERBI.md).

    python scripts/pbip.py                                   on Windows, with the data folder of this copy
    python scripts/pbip.py --carpeta D:\\datos\\plant-maintenance-analytics\\exports\\powerbi
    python scripts/pbip.py --forzar                          also over a project saved by Power BI Desktop
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pma.cli import main  # noqa: E402

if __name__ == "__main__":
    main(["pbip", *sys.argv[1:]])
