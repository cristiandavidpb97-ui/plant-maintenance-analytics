"""Single place for the folders of the project."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "plant.yaml"
DATA_RAW = ROOT / "data" / "raw"
DATA_TRUTH = ROOT / "data" / "truth"
WAREHOUSE = ROOT / "data" / "warehouse" / "pma.duckdb"
TRANSFORM = ROOT / "transform"
SEEDS = TRANSFORM / "seeds"
SQL_ANALYSIS = ROOT / "sql" / "analysis"
EXPORTS = ROOT / "exports" / "powerbi"
OUTPUTS = ROOT / "outputs"
FIGURES = OUTPUTS / "figures"
FONTS = ROOT / "assets" / "fonts"


def load_config(path: Path = CONFIG) -> dict:
    import yaml

    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)
