# What I built vs. what was generated with AI

I use AI coding tools (Claude) the way a junior analyst uses a senior engineer: to go faster and to learn by reading
working code. This file keeps me honest about what I can defend in an interview.

## Mine

- **The domain.** I work as an electromechanical maintenance technician. I know what a work order is, how it gets
  filled in badly at the end of a shift, and which numbers a supervisor asks for. The errors this project cleans are
  the ones I see at work.
- **The decision to simulate.** Nothing in this repository comes from my employer: no data, no names, no photos. The
  plant is fictional on purpose.
- **The review.** Before publishing I complete the checklist below. What I cannot explain, I do not claim.

## Still to do

- **The Power BI check.** The generated project has not been opened in Power BI Desktop yet. When I open it, refresh it
  and my cards match `powerbi/valores_esperados.csv`, I tick the box below and write here the date and the version of
  Power BI Desktop. I also build the model once by hand from the kit, so I can explain every table, relationship and
  measure.

## Generated with AI, then reviewed by me

- The plant simulator, the loader, the dbt project (models, macros, seeds and tests), the analysis queries, the
  validation against the answer key, the cost simulator, the figures, the PDF report, the Streamlit app, the Power BI
  kit (M queries, DAX measures, theme and page mock-ups), the Power BI project that is written from it (the TMDL model,
  the PBIR pages and the checks against Microsoft's schemas), the tests, the CI workflow and the documentation.

## Before I publish (checklist)

- [ ] I ran `python scripts/run_pipeline.py` and `pytest -q` on my own computer and both finished clean.
- [ ] I opened every raw file and found by hand at least three of the errors the rules repair.
- [ ] I read every model in `transform/models/intermediate` and can say which rule each one applies.
- [ ] I ran the 18 queries one CTE at a time and solved the 12 exercises in `docs/EJERCICIOS_SQL.md`.
- [ ] I opened `powerbi/mantenimiento_planta.pbip`, refreshed it, and my cards match `powerbi/valores_esperados.csv`.
- [ ] I built the Power BI model once by hand from the kit (path B of `powerbi/GUIA_POWERBI.md`).
- [ ] I changed one thing in `config/plant.yaml`, regenerated the data and predicted the effect before looking.
- [ ] I adjusted this file so that it says exactly what I did.

## What I can explain in an interview (checklist)

- [ ] Why the raw files are loaded as text and every fix is written in SQL.
- [ ] How `row_number()` picks the right copy of a duplicated order, and why `select distinct` is not enough.
- [ ] The interval-overlap join that splits a stop over scheduled shifts, drawn on paper.
- [ ] How a missing finish date is imputed from the production stop log, and how I know the estimate is good.
- [ ] The grain of the five fact tables and why MTBF needs two of them.
- [ ] Why indicators are ratios of sums and never averages of ratios.
- [ ] What `source`, `ref`, a seed, a macro and a test are in dbt.
- [ ] `CALCULATE`, `DIVIDE`, `DATESINPERIOD` and `ALLSELECTED` in my own measures, and why the Pareto has no Top 10 filter.
- [ ] What a Power BI project is (the model in TMDL, the report in PBIR) and why it suits git better than a `.pbix`.
- [ ] The difference between MTTR, response time, waiting time and production downtime.
- [ ] How a control group shows that the seal redesign worked.
- [ ] What the validation against the answer key proves, and what it does not prove with real data.
