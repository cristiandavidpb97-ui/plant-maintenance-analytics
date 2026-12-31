# Plant Maintenance Analytics

**From the messy exports of a maintenance system to the numbers a plant decides with: MTBF, MTTR, availability and cost per machine and component.**

[![CI](https://github.com/cristiandavidpb97-ui/plant-maintenance-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/cristiandavidpb97-ui/plant-maintenance-analytics/actions)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![dbt](https://img.shields.io/badge/dbt-1.12-orange)
![SQL](https://img.shields.io/badge/SQL-DuckDB%20%7C%20PostgreSQL-informational)
![License](https://img.shields.io/badge/license-MIT-green)

I work in industrial maintenance, so I know what a work-order export really looks like: the same order twice, start and
finish dates swapped, a machine typed six different ways, "se repara falla" as the only description. This project takes
files like those and turns them into a tested data model and into decisions.

The plant is **fictional** and the data is **simulated**: nothing here comes from a real company. That is deliberate.
A simulator knows what really happened, so the cleaned model can be scored against the truth instead of being trusted.

![Same data, two answers](outputs/figures/15_sin_limpiar_vs_limpio.png)

*Read straight from the exports, the mean repair time is 41.6 hours. After the cleaning it is 5.4 hours, and the
simulator's answer key says 5.4. Sixty work orders with a mistyped year were enough to do that.*

## Results at a glance

| | |
|---|---|
| Source data | 10 raw files, 93,662 rows: 3 yearly work-order exports with different layouts, spare-part issues, production stop log, asset register |
| Plant | 73 machines in 7 areas, 17,750 work orders, January 2024 to October 2026 |
| Data model | 40 dbt models: 11 staging, 9 intermediate, 20 marts (**9 dimensions, 5 fact tables**, 4 reporting tables, 2 data-quality tables) |
| Data quality | **21 rules** found 9,675 problem rows and repaired 92 %; every repair is flagged in a column |
| Tests | **184 dbt data tests** + 86 pytest tests; all 18 analysis queries return identical results on DuckDB and PostgreSQL 16 |
| Accuracy against the truth | Breakdowns counted exactly (4,193); MTBF within 0.1 %; unplanned downtime within 2 %; cost within 0.1 % |
| Plant indicators | Availability 97.6 % · MTBF 276 h · MTTR 5.4 h (median 1.6 h) |
| Money | Maintenance COP 1,992 M per year; production lost to breakdowns COP 9,208 M per year |

## What the analysis found

Each pattern was planted in the simulator and recovered by a SQL query that knows nothing about it
([findings in Spanish](docs/HALLAZGOS.md), [query results](docs/SQL_RESULTS.md)).

1. **A few machines carry the cost.** 33 of 73 machines explain 80 % of the cost of breakdowns once lost production is
   added to repair cost; ranking by repair cost alone points at the wrong machines.
2. **Skipped preventive work is paid for later.** Compliance in injection moulding fell to 13 % for four months;
   breakdowns rose 37 % over the following five months and came back down when the plan resumed.
3. **Repairs waited for parts.** The CMMS has no "waiting" field, so it is derived (clock time minus hands-on time).
   For three months, 22 % of hydraulic repairs waited more than 8 hours, against 7 % the rest of the time.
4. **Hoses fail again.** 31 % of hose failures repeat on the same machine within 7 days; other components, 5 %.
5. **A redesign that worked.** Hydraulic failures on press PH-07 fell 79 % after a seal redesign while the nine other
   presses, used as a control group, did not improve.
6. **No instrument technician when needed.** An instrumentation breakdown loses 3.9 hours of production in the morning
   and 7.3 in the afternoon: that trade only works the morning shift.

A small cost simulator turns four of these into money (net present value at 12 % over three years, payback):
see the [last table of the findings](docs/HALLAZGOS.md#qué-vale-la-pena-hacer) or the *Simulador* page of the app.

![Preventive compliance and failures](outputs/figures/05_preventivo_vs_fallas.png)

## How it works

```mermaid
flowchart LR
    A["CMMS exports<br/>3 layouts, 2 encodings"] --> R[("raw<br/>everything as text")]
    B["ERP: spare-part issues"] --> R
    C["Production stop log"] --> R
    R --> S["staging<br/>typed and decoded"]
    S --> I["intermediate<br/>21 cleaning rules"]
    I --> M["marts<br/>star schema"]
    M --> Q["18 SQL analyses"]
    M --> P["Power BI project"]
    M --> T["Streamlit app"]
    M --> V["validation against<br/>the answer key"]
```

1. **Extract and load.** A small Python loader copies every file into the warehouse as text, adding only the file name
   and the line number. No cleaning in Python: every fix lives in SQL, where it can be read, tested and counted.
2. **Transform with dbt.** Staging models type and decode each layout. Intermediate models apply the rules:
   deduplicate, resolve machine codes and technician names, swap inverted dates, fix mistyped years, impute missing
   finish dates from the production stop log, classify empty components from the free text, reclassify breakdowns
   filed as preventive work. Downtime is split over scheduled shifts with an interval-overlap join.
3. **Star schema.** Five fact tables at different grains share nine conformed dimensions, so indicators that need two
   facts (MTBF = operating hours ÷ breakdowns) are a ratio of sums.
4. **Validate.** The cleaned indicators are compared with the simulator's answer key, order by order and month by month.

```mermaid
erDiagram
    dim_date ||--o{ fct_work_orders : ""
    dim_asset ||--o{ fct_work_orders : ""
    dim_shift ||--o{ fct_work_orders : ""
    dim_order_type ||--o{ fct_work_orders : ""
    dim_component ||--o{ fct_work_orders : ""
    dim_failure_mode ||--o{ fct_work_orders : ""
    dim_technician ||--o{ fct_work_orders : ""
    dim_date ||--o{ fct_asset_shift : ""
    dim_asset ||--o{ fct_asset_shift : ""
    dim_shift ||--o{ fct_asset_shift : ""
    dim_date ||--o{ fct_parts_usage : ""
    dim_asset ||--o{ fct_parts_usage : ""
    dim_part ||--o{ fct_parts_usage : ""
    dim_date ||--o{ fct_production_stops : ""
    dim_asset ||--o{ fct_production_stops : ""
    dim_date ||--o{ fct_pm_compliance : ""
    dim_asset ||--o{ fct_pm_compliance : ""
    dim_pm_plan ||--o{ fct_pm_compliance : ""
```

| Fact table | Grain | Rows |
|---|---|---|
| `fct_work_orders` | one work order | 17,750 |
| `fct_asset_shift` | one machine in one scheduled shift | 147,913 |
| `fct_parts_usage` | one work order and spare part, net of returns | 11,235 |
| `fct_production_stops` | one stop logged by production | 41,771 |
| `fct_pm_compliance` | one preventive job that was due | 8,722 |

## What is inside

```
plant-maintenance-analytics/
├── config/plant.yaml        The fictional plant: machines, failure behaviour, planted patterns, error rates
├── data/raw/                The "exports" the pipeline reads (CSV and XLSX, deliberately messy)
├── data/truth/              The simulator's answer key (never read by the pipeline, only by the validation)
├── src/pma/simulate/        Plant simulator: Weibull failures, imperfect maintenance, crews, spare parts
├── src/pma/                 Loader, validation, cost simulator, figures, PDF report, command line
├── transform/               The dbt project: models, seeds, macros, tests (DuckDB and PostgreSQL targets)
├── sql/analysis/            18 portfolio queries, each with the question, the technique and how to read it
├── exports/powerbi/         The star schema as CSV: one source for Power BI and for the app
├── powerbi/                 Power BI project (.pbip: TMDL model, PBIR report) and its kit: M queries, 37 DAX
│                            measures, theme, page mock-ups, expected values
├── app/                     Streamlit app (Home + 5 pages, in Spanish)
├── assets/fonts/            Typeface of the charts, bundled so they render the same on every machine
├── docs/                    Spanish walkthrough, interview Q&A, findings, data quality, dictionary, architecture
├── outputs/                 Figures, query results, validation tables and the PDF report
└── tests/                   pytest: simulator, cleaning accuracy, findings, cost simulator, deliverables
```

## Quick start

```bash
git clone https://github.com/cristiandavidpb97-ui/plant-maintenance-analytics.git
cd plant-maintenance-analytics
python -m venv .venv && .venv\Scripts\activate      # Windows (source .venv/bin/activate on Linux/macOS)
pip install -r requirements-dev.txt

python scripts/run_pipeline.py     # load, dbt build, export, queries, validation, figures, report (about 30 s)
pytest -q                          # 86 tests
streamlit run app/Home.py          # the app at http://localhost:8501
```

Work with dbt directly:

```bash
cd transform
dbt build --profiles-dir .                     # DuckDB (default)
dbt build --profiles-dir . --select marts      # only the star schema
dbt docs generate --profiles-dir . && dbt docs serve --profiles-dir .
```

Run the same project on PostgreSQL (set `PMA_PG_HOST`, `PMA_PG_PORT`, `PMA_PG_USER`, `PMA_PG_PASSWORD`, `PMA_PG_DB`):

```bash
pip install dbt-postgres psycopg2-binary
python scripts/run_pipeline.py --target postgres
PMA_TEST_POSTGRES=1 pytest tests/test_postgres_parity.py     # every query: same result on both engines
```

Change the plant: edit `config/plant.yaml` and run `python scripts/run_pipeline.py --simulate`.

The Power BI report is a Power BI project, [powerbi/mantenimiento_planta.pbip](powerbi/mantenimiento_planta.pbip): the
model in TMDL (17 data tables, 20 relationships, 37 measures) and the three pages in PBIR, as text files.
`python scripts/pbip.py` writes it from the same kit, and the tests validate it against Microsoft's JSON schemas and
check every table, column and measure it uses. To open it, press Refresh in Power BI Desktop; if the repository is not in
`C:\datos\plant-maintenance-analytics`, first set the `CarpetaDatos` parameter to your `exports\powerbi` folder
(or run `python scripts/pbip.py` on Windows). [powerbi/GUIA_POWERBI.md](powerbi/GUIA_POWERBI.md) (Spanish) explains
that and how to build the same report by hand.

![Power BI page mock-up](powerbi/mockups/pagina_1_confiabilidad.png)

## SQL worth reading

| Query | Technique |
|---|---|
| [`03_asset_system_outliers.sql`](sql/analysis/03_asset_system_outliers.sql) | Exposure-normalised rates, a machine × system grid, window functions to compare each machine with its peers |
| [`05_pm_compliance_vs_failures.sql`](sql/analysis/05_pm_compliance_vs_failures.sql) | Leading and lagging indicator joined with a window frame over the two previous months |
| [`07_improvement_before_after.sql`](sql/analysis/07_improvement_before_after.sql) | Before/after comparison with a control group |
| [`int_downtime__by_shift.sql`](transform/models/intermediate/int_downtime__by_shift.sql) | Interval-overlap join that splits downtime over scheduled shifts |
| [`int_work_orders__cleaned.sql`](transform/models/intermediate/int_work_orders__cleaned.sql) | A second source (production stops) repairs the first (missing finish dates) |
| [`int_work_orders__classified.sql`](transform/models/intermediate/int_work_orders__classified.sql) | Keyword dictionary over free text, longest match wins |
| [`dq_kpi_impact.sql`](transform/models/marts/quality/dq_kpi_impact.sql) | The same indicators computed naively and cleanly, side by side |

The models avoid engine-specific SQL (no `QUALIFY`, no `SELECT * EXCLUDE`); the one place where DuckDB and PostgreSQL
differ, parsing text into timestamps, is a dispatched macro. The project also parses with dbt's v2 parser.

## Honest limits

- **The data is simulated.** The keyword dictionary comes from the same vocabulary the simulator writes with, so the
  classification accuracy here (98 %) is a ceiling. In a real plant the dictionary is built by reading what does not match.
- **The simulator is a model, not a plant.** Weibull lives, imperfect-maintenance age reduction and staffing rules are
  documented assumptions ([docs/SIMULADOR.md](docs/SIMULADOR.md)); they make the data plausible, not real.
- **Downtime cost is an upper bound.** It assumes every stopped hour is lost production.
- **The Power BI project has not been opened in Power BI Desktop yet.** It was generated and checked on Linux, and the
  schema and reference checks run in CI, but only Power BI Desktop computes the measures. Step 7 of the guide compares
  the cards with `powerbi/valores_esperados.csv`.

## Author

Cristian Pérez, electromechanical technician and mechatronics engineer moving into data analytics.
Second project of my data portfolio. See [WHAT_I_BUILT.md](WHAT_I_BUILT.md) for how the work was split between me and AI tooling.

Code under the [MIT license](LICENSE). The charts use the Inter typeface, bundled under the
[SIL Open Font License](assets/fonts/OFL.txt).
