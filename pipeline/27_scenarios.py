"""
pipeline/27_scenarios.py
========================
What-If scenarios for the report's Scenario slicer (v2 P1-17). A scenario is one value for each What-If slider:

    your decisions      PRICE_CHANGE, COMMISSION_CHANGE, ADMIN_CHANGE, NB_GROWTH
    market and claims   FREQUENCY_TREND, CLAIMS_INFLATION, PRICE_CASE (one of [optimizer.sensitivity_cases])

Two kinds, written together to <dims>/dim_scenario.csv:
  Preset  "No change" (every slider at 0%, base price reaction) and the company's [scenarios] presets in config.toml.
  Saved   rows of dbo.Scenarios in the results database (settings_db.py) when [results_db] is set, else of
          <data>/scenarios_saved.csv. Later an APEX page adds them from the What-If page's Save link
          ([scenarios] save_url, carried in the SAVE_URL column for the report's link measure).

Every scenario is checked before the report sees it: price on the optimizer's price grid (fact_scenario_results),
each other slider inside its slider's range, a known price reaction. A scenario that fails is left out and named.

Run as a step (no arguments), or by hand:
    python pipeline/27_scenarios.py add --name "Growth plan" --price 0.05 --nb-growth 0.10 [--case low] [--note ...]
    python pipeline/27_scenarios.py list
    python pipeline/27_scenarios.py retire --id 3        (saved scenarios only; the row stays in the table)
then run this step again (or the pipeline) and refresh the report.
"""
from __future__ import annotations

import argparse
import getpass
import sys
from datetime import datetime

import pandas as pd

import settings_db
from settings import S

# The What-If sliders' ranges: the same as the report's slider tables ('WI ...' in powerbi/model/tables). They are
# method constants of the page, not company figures; change both together.
SLIDER_RANGES = {
    "COMMISSION_CHANGE": (-1.00, 1.00),
    "ADMIN_CHANGE": (-0.50, 1.00),
    "NB_GROWTH": (-1.00, 1.00),
    "FREQUENCY_TREND": (-0.50, 0.50),
    "CLAIMS_INFLATION": (-0.20, 0.50),
}
SLIDERS = ["PRICE_CHANGE", "COMMISSION_CHANGE", "ADMIN_CHANGE", "NB_GROWTH", "FREQUENCY_TREND", "CLAIMS_INFLATION"]
COLUMNS = ["SCENARIO_KEY", "SCENARIO_LABEL", "SCENARIO_NAME", "KIND", "STATUS", *SLIDERS, "PRICE_CASE", "SCOPE",
           "NOTE", "SAVED_BY", "SAVED_AT", "SORT", "SAVE_URL"]
LOCAL_FILE = S.output_root / "scenarios_saved.csv"
CFG = S.config.get("scenarios", {})


def price_grid() -> list[float]:
    path = S.facts_dir / "fact_scenario_results.csv"
    if not path.exists():
        sys.exit(f"{path} is missing: run step 9 first.")
    return sorted(round(float(v), 4) for v in pd.read_csv(path, usecols=["premium_change"])["premium_change"].unique())


def cases() -> list[str]:
    return list(S.config["optimizer"]["sensitivity_cases"])


def problems(row: dict, grid: list[float], known_cases: list[str]) -> list[str]:
    out = []
    p = float(row.get("PRICE_CHANGE") or 0)
    if not any(abs(p - g) < 1e-6 for g in grid):
        out.append(f"price {p:+.2%} is not on the price grid ({grid[0]:+.0%} to {grid[-1]:+.0%} in steps)")
    for col, (lo, hi) in SLIDER_RANGES.items():
        v = float(row.get(col) or 0)
        if not lo - 1e-9 <= v <= hi + 1e-9:
            out.append(f"{col.lower()} {v:+.2%} is outside {lo:+.0%} to {hi:+.0%}")
    if (row.get("PRICE_CASE") or "base") not in known_cases:
        out.append(f"price reaction '{row.get('PRICE_CASE')}' is not one of {known_cases}")
    return out


def presets() -> list[dict]:
    rows = [{"SCENARIO_NAME": "No change", "NOTE": "Every slider at 0%: the forecast and the engine's own assumptions",
             "PRICE_CASE": "base"}]
    for p in CFG.get("presets", []):
        rows.append({"SCENARIO_NAME": p["name"], "NOTE": p.get("note", ""),
                     "PRICE_CASE": p.get("price_case", "base"),
                     **{c: p.get(c.lower(), 0.0) for c in SLIDERS}})
    for i, r in enumerate(rows, 1):
        r.update({"SCENARIO_KEY": f"P{i}", "KIND": "Preset", "STATUS": "approved", "SAVED_BY": "config.toml",
                  "SORT": i})
    return rows


def saved() -> list[dict]:
    if settings_db.configured():
        with settings_db.connect() as conn:
            rows = settings_db.saved_scenarios(conn)
    elif LOCAL_FILE.exists():
        df = pd.read_csv(LOCAL_FILE)
        rows = df[df["STATUS"] != "retired"].to_dict("records")
    else:
        rows = []
    for r in rows:
        r["SCENARIO_KEY"] = f"S{int(r['SCENARIO_ID'])}"
        r["KIND"] = "Saved"
        r["SORT"] = 100 + int(r["SCENARIO_ID"])
    return rows


def build() -> None:
    grid, known = price_grid(), cases()
    rows, dropped = [], []
    preset_rows = presets()
    if settings_db.configured():
        # the report reads dbo.vScenarios live (DirectQuery): it needs the presets and the same checks as here
        with settings_db.connect() as conn:
            settings_db.sync_scenario_rules(conn, [{**p, **{c: p.get(c, 0.0) for c in SLIDERS}} for p in preset_rows],
                                            grid, known, SLIDER_RANGES, CFG.get("save_url", ""))
    for r in preset_rows + saved():
        for c in SLIDERS:
            r[c] = round(float(r.get(c) or 0), 4)
        r["PRICE_CASE"] = r.get("PRICE_CASE") or "base"
        bad = problems(r, grid, known)
        if bad:
            dropped.append(f"{r['KIND']} '{r['SCENARIO_NAME']}': " + "; ".join(bad))
            continue
        when = pd.to_datetime(r.get("SAVED_AT")) if r.get("SAVED_AT") else None
        r["SAVED_AT"] = when.strftime("%Y-%m-%d %H:%M") if when is not None else ""
        r["SCENARIO_LABEL"] = (r["SCENARIO_NAME"] if r["KIND"] == "Preset"
                               else f"{r['SCENARIO_NAME']} (#{r['SCENARIO_KEY'][1:]}"
                                    f"{', ' + r['STATUS'] if r.get('STATUS') != 'approved' else ''})")
        r["SAVE_URL"] = CFG.get("save_url", "")
        rows.append(r)
    out = pd.DataFrame(rows).reindex(columns=COLUMNS)
    path = S.dims_dir / "dim_scenario.csv"
    out.to_csv(path, index=False, encoding="utf-8")
    source = "dbo.Scenarios" if settings_db.configured() else LOCAL_FILE.name
    print(f"  {sum(out['KIND'] == 'Preset')} presets, {sum(out['KIND'] == 'Saved')} saved ({source})")
    for d in dropped:
        print(f"  LEFT OUT {d}")
    print(f"Wrote {path}")


def save(values: dict) -> tuple[int | None, list[str]]:
    """Checks and saves one scenario (the command line and save_service.py both use it), then rewrites
    dim_scenario.csv. values: SCENARIO_NAME, the slider columns, PRICE_CASE, SCOPE, NOTE, STATUS, SAVED_BY.
    Returns (new id, []) or (None, the problems)."""
    if not str(values.get("SCENARIO_NAME") or "").strip():
        return None, ["the scenario has no name"]
    bad = problems(values, price_grid(), cases())
    if bad:
        return None, bad
    if settings_db.configured():
        with settings_db.connect() as conn:
            new_id = settings_db.add_scenario(conn, values)
    else:
        old = pd.read_csv(LOCAL_FILE) if LOCAL_FILE.exists() else pd.DataFrame(columns=settings_db.SCENARIO_FIELDS)
        new_id = int(old["SCENARIO_ID"].max()) + 1 if len(old) else 1
        row = {**values, "SCENARIO_ID": new_id,
               "SAVED_BY": values.get("SAVED_BY") or f"{getpass.getuser()} (command line)",
               "SAVED_AT": datetime.now().isoformat(timespec="seconds")}
        pd.concat([old, pd.DataFrame([row])], ignore_index=True).reindex(
            columns=settings_db.SCENARIO_FIELDS).to_csv(LOCAL_FILE, index=False, encoding="utf-8")
    build()
    return new_id, []


def add(args) -> None:
    values = {"SCENARIO_NAME": args.name, "PRICE_CHANGE": args.price, "COMMISSION_CHANGE": args.commission,
              "ADMIN_CHANGE": args.admin, "NB_GROWTH": args.nb_growth, "FREQUENCY_TREND": args.frequency,
              "CLAIMS_INFLATION": args.inflation, "PRICE_CASE": args.case, "SCOPE": args.scope, "NOTE": args.note,
              "STATUS": args.status}
    new_id, bad = save(values)
    if bad:
        sys.exit("Not saved: " + "; ".join(bad))
    print(f"Saved scenario #{new_id} '{args.name}'.")


def show() -> None:
    build()
    df = pd.read_csv(S.dims_dir / "dim_scenario.csv")
    print(df[["SCENARIO_KEY", "SCENARIO_LABEL", *SLIDERS, "PRICE_CASE"]].to_string(index=False))


def retire(args) -> None:
    if settings_db.configured():
        with settings_db.connect() as conn:
            settings_db.set_scenario_status(conn, args.id, "retired")
    else:
        df = pd.read_csv(LOCAL_FILE)
        df.loc[df["SCENARIO_ID"] == args.id, "STATUS"] = "retired"
        df.to_csv(LOCAL_FILE, index=False, encoding="utf-8")
    print(f"Scenario #{args.id} retired.")
    build()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("add", help="save a scenario")
    a.add_argument("--name", required=True)
    a.add_argument("--price", type=float, default=0.0, help="price change, e.g. 0.05 = +5%%")
    a.add_argument("--commission", type=float, default=0.0)
    a.add_argument("--admin", type=float, default=0.0)
    a.add_argument("--nb-growth", type=float, default=0.0)
    a.add_argument("--frequency", type=float, default=0.0)
    a.add_argument("--inflation", type=float, default=0.0)
    a.add_argument("--case", default="base", help="price reaction: one of [optimizer.sensitivity_cases]")
    a.add_argument("--scope", default=None, help="what it was made for, e.g. 'Central | Motor Private'")
    a.add_argument("--note", default=None)
    a.add_argument("--status", default="draft", choices=["draft", "approved"])
    sub.add_parser("list", help="list the scenarios the report will show")
    r = sub.add_parser("retire", help="hide a saved scenario")
    r.add_argument("--id", type=int, required=True)
    args = ap.parse_args()
    {"add": add, "list": lambda _: show(), "retire": retire}.get(args.cmd, lambda _: build())(args)


if __name__ == "__main__":
    main()
