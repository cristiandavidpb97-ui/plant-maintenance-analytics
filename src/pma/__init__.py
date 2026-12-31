"""Plant Maintenance Analytics: from a messy CMMS export to reliability and cost KPIs."""

__version__ = "1.0.0"

import os

# openpyxl writes slightly different XML when lxml happens to be installed. Turning that off before anything
# imports it makes data/raw/equipos.xlsx identical on every machine.
os.environ.setdefault("OPENPYXL_LXML", "False")
