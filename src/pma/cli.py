"""Command line of the project:  python -m pma <command>

    simulate   rebuild data/raw, data/truth and the mapping seeds from config/plant.yaml
    load       copy the raw exports into the warehouse (schema raw)
    build      dbt build: seeds, models and tests
    export     write the star schema to exports/powerbi/*.csv
    queries    run sql/analysis/*.sql and keep the results
    validate   compare the cleaned model with the answer key
    powerbi    write the generated parts of the Power BI kit (M queries, relationships, expected values) and say
               whether the Power BI project still matches the data
    pbip       write the Power BI project powerbi/mantenimiento_planta.pbip and check it (also: scripts/pbip.py)
    figures    draw the charts and the Power BI mock-ups
    report     write docs/HALLAZGOS.md and the PDF report
    docs       write docs/DICCIONARIO.md
    all        load, build, export, queries, validate, powerbi, figures, report and docs, in that order
"""

from __future__ import annotations

import argparse
import sys
import time

STEPS = ("load", "build", "export", "queries", "validate", "powerbi", "figures", "report", "docs")


def run_step(step: str, target: str) -> None:
    if step == "simulate":
        from .simulate.run import generate

        out = generate()
        print(f"  {len(out['tables']['work_orders']):,} work orders, {len(out['injected']):,} injected errors")
    elif step == "load":
        from .load import load

        print(f"  {sum(load(target).values()):,} rows into schema raw ({target})")
    elif step == "build":
        from .warehouse import run_dbt, write_build_info

        if not run_dbt("build", target=target):
            raise SystemExit("dbt build failed: see the messages above")
        info = write_build_info(target)
        print(f"  {info['models']} models, {info['tests']} tests and {info['seeds']} seeds on {info['adapter']}")
    elif step == "export":
        from .export import export_all

        print(f"  {len(export_all(target=target))} tables to exports/powerbi")
    elif step == "queries":
        from . import queries

        results = queries.run_all(target)
        queries.write_results_doc(results)
        print(f"  {len(results)} queries, results in outputs/queries and docs/SQL_RESULTS.md")
    elif step == "validate":
        from . import validate

        res = validate.run(target)
        validate.write_doc(res, target)
        worst = res["plant"]["clean_error_pct"].abs().max()
        print(f"  largest error of a cleaned plant indicator against the truth: {worst:.2f} %")
    elif step == "powerbi":
        from . import powerbi_kit, powerbi_pbip

        print(f"  {len(powerbi_kit.write_all())} files in powerbi/")
        # the project is only written on request (scripts/pbip.py): it may hold changes saved from Power BI Desktop
        try:
            stale = powerbi_pbip.stale_files()
        except Exception as e:  # noqa: BLE001 - a notice must never stop the pipeline
            stale = [f"could not compare it ({type(e).__name__}: {e})"]
        if stale and powerbi_pbip.saved_by_desktop():
            print("  the Power BI project was saved by Power BI Desktop: keep those changes (commit them) or discard them "
                  "(python scripts/pbip.py --forzar)")
        elif stale:
            print(f"  the Power BI project does not match the kit and the data ({len(stale)} file{'s' * (len(stale) != 1)}): "
                  "run python scripts/pbip.py")
    elif step == "figures":
        import pandas as pd

        from . import mockups, paths, plots

        results = {p.name[:2]: pd.read_csv(p) for p in sorted((paths.OUTPUTS / "queries").glob("*.csv"))}
        plant = pd.read_csv(paths.OUTPUTS / "validation" / "plant_kpis_naive_clean_true.csv")
        made = plots.make_all(results, plant) + mockups.make_all()
        print(f"  {len(made)} images")
    elif step == "report":
        from . import findings, report

        f = findings.compute()
        findings.write_doc(f)
        print(f"  {report.build(f)}")
    elif step == "docs":
        from . import dictionary

        dictionary.write_doc()
        print("  docs/DICCIONARIO.md")
    else:
        raise SystemExit(f"unknown command: {step}")


def pbip(folder: str | None, force: bool = False) -> int:
    """Write the Power BI project with the data folder of this copy (or `folder`) and check it. Returns the number of
    problems, or 1 when it could not be written."""
    import os
    from pathlib import Path

    from . import pbip_check, powerbi_pbip

    try:
        files = powerbi_pbip.write_all(folder=folder or powerbi_pbip.local_folder(), force=force)
    except (ValueError, powerbi_pbip.SavedByDesktop) as e:
        print(f"  {e}")
        return 1
    folder = powerbi_pbip.current_folder()
    s = pbip_check.summary()
    print(f"  {len(files)} files: {s['data_tables']} tables of data and the measure table, {s['relationships']} relationships, "
          f"{s['measures']} measures, {s['pages']} pages, {s['visuals']} visuals")
    print(f"  data folder (parameter CarpetaDatos): {folder}")
    if os.name == "nt" and not (Path(folder) / "fct_work_orders.csv").exists():
        print("  WARNING: that folder does not hold the CSV files of exports/powerbi: Power BI will not find them")
    problems = pbip_check.check()
    for p in problems:
        print(f"  PROBLEM: {p}")
    print("  every check passed: open powerbi/mantenimiento_planta.pbip and press Refresh" if not problems
          else f"  {len(problems)} problems")
    return len(problems)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="pma", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("simulate", *STEPS, "all", "pbip"))
    parser.add_argument("--target", choices=("duckdb", "postgres"), default="duckdb", help="warehouse to use (default: duckdb)")
    parser.add_argument("--simulate", action="store_true", help="with 'all': regenerate the data first")
    parser.add_argument("--carpeta", help="with 'pbip': folder of the CSV files for Power BI (default: exports/powerbi of this copy)")
    parser.add_argument("--forzar", action="store_true", help="with 'pbip': write over a project saved by Power BI Desktop")
    args = parser.parse_args(argv)
    if args.command == "pbip":
        print("[pbip]")
        raise SystemExit(1 if pbip(args.carpeta, args.forzar) else 0)
    steps = ((["simulate"] if args.simulate else []) + list(STEPS)) if args.command == "all" else [args.command]
    for step in steps:
        start = time.time()
        print(f"[{step}]")
        run_step(step, args.target)
        print(f"  done in {time.time() - start:.1f} s")


if __name__ == "__main__":
    main(sys.argv[1:])
