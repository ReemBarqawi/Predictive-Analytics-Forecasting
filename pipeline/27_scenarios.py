"""
pipeline/27_scenarios.py
========================
What-If scenarios for the report's Scenario slicer (v2 P1-17). A scenario is one value for each What-If slider:

    your decisions      PRICE_CHANGE, COMMISSION_CHANGE, ADMIN_CHANGE, NB_GROWTH
    market and claims   FREQUENCY_TREND, CLAIMS_INFLATION, PRICE_CASE (one of [optimizer.sensitivity_cases])

Two kinds, written together to <dims>/dim_scenario.csv (one row per plan, the report's Scenario slicer):
  Preset  "No change" (every slider at 0%, base price reaction) and the company's [scenarios] presets in config.toml.
          A preset applies to every segment.
  Saved   rows of dbo.Scenarios in the results database (settings_db.py) when [results_db] is set, else of
          <data>/scenarios_saved.csv. Later an APEX page adds them from the What-If page's Save link
          ([scenarios] save_url, carried in the SAVE_URL column for the report's link measure).

Plans (2026-12-03). A saved row is one save of one selection (SCOPE "zone | class | type"); rows with the same
PLAN_ID make one plan, whose id is its first row's SCENARIO_ID (PLAN_ID empty = a plan of its own). Each segment of
the optimizer (fact_scenario_results' segment_id) gets the values of the plan's latest save that covers it, written to
<dims>/dim_scenario_segment.csv (SCENARIO_KEY, segment_id, PRICE_CHANGE, COMMISSION_CHANGE, ADMIN_CHANGE, NB_GROWTH):
the report prices each segment at its own values and adds them up. Segments no save covers stay at no change (no
row). Since 2026-12-06 the market and claims sliders (FREQUENCY_TREND, CLAIMS_INFLATION, PRICE_CASE) are per segment
too, in the same file: a plan changes nothing outside the segments it covers in its totals. The plan's dim_scenario
row carries its newest values (the newest save's segment, everything merged): the report shows them on a selection the
plan does not cover at all, so a plan can be tried on another segment and saved from there.

Per-slider saves (2026-12-06). A save sets only the sliders the user moved (SET_FIELDS, comma separated column names;
empty = every slider, as saves before this date). Within a plan the newest value of each slider wins, segment by segment
for every slider; a slider no save sets stays at no change. A new plan may
start from another plan (BASE_PLAN_ID): it holds that plan's saves made before the new plan, then its own.

Every scenario is checked before the report sees it: price on the optimizer's price grid (fact_scenario_results),
each other slider inside its slider's range, a known price reaction. A scenario that fails is left out and named.

Run as a step (no arguments), or by hand:
    python pipeline/27_scenarios.py add --name "Growth plan" --price 0.05 --nb-growth 0.10 [--case low] [--note ...]
    python pipeline/27_scenarios.py add --plan 24 --price 0.08 --scope "Western | Fire | All types"   (into plan #24)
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

import portfolio_plan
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
# every slider is decided per segment (2026-12-06: the market and claims ones too, so a segment the plan does not
# cover is at no change for everything, and a plan may hold a different claims view per line)
SEGMENT_VALUES = ["PRICE_CHANGE", "COMMISSION_CHANGE", "ADMIN_CHANGE", "NB_GROWTH", "FREQUENCY_TREND",
                  "CLAIMS_INFLATION", "PRICE_CASE"]
NO_CHANGE = {c: 0.0 for c in SEGMENT_VALUES} | {"PRICE_CASE": "base"}
COLUMNS = ["SCENARIO_KEY", "SCENARIO_LABEL", "SCENARIO_NAME", "KIND", "STATUS", *SLIDERS, "PRICE_CASE", "SCOPE",
           "NOTE", "SAVED_BY", "SAVED_AT", "SORT", "SAVE_URL", "PLAN_ID", "SAVES", "SEGMENTS"]
SEGMENT_COLUMNS = ["SCENARIO_KEY", "segment_id", *SEGMENT_VALUES]
SETTABLE = [*SLIDERS, "PRICE_CASE"]       # what a save can set (SET_FIELDS names some of them)
LOCAL_FILE = S.input_root / "scenarios_saved.csv"
CFG = S.config.get("scenarios", {})

# Opening a scenario = a link to the Power BI report (?filter=..., works on Report Server, tested 2026-12-03) that
# filters the "SL ..." tables: copies of the sliders' values that no slicer uses. Not the slider tables themselves:
# each What-If slider keeps a saved selection (0) in the report, and a link filter on the same column would be
# combined with it and match nothing. The What-If input measures read SL first (when filtered), then the slider.
# These are the report's own table and column names (powerbi/model/tables), method constants of the page.
LINK_FIELDS = {
    "PRICE_CHANGE": ("SL Price", "Scenario price change"),
    "COMMISSION_CHANGE": ("SL Commission", "Scenario commission change"),
    "ADMIN_CHANGE": ("SL Admin", "Scenario admin change"),
    "NB_GROWTH": ("SL NB Growth", "Scenario NB growth"),
    "FREQUENCY_TREND": ("SL Frequency", "Scenario frequency trend"),
    "CLAIMS_INFLATION": ("SL Inflation", "Scenario claims inflation"),
    "PRICE_CASE": ("SL Case", "Scenario price reaction"),
}
# The selection a scenario was saved on: SCOPE as [WI Save Link] writes it, "zone | class | type", where
# "All ..." means nothing was picked (no filter).
SCOPE_FIELDS = [("dim_zone_summary", "ZONE", "All zones"), ("dim_business_class", "CLASS_DESC", "All classes"),
                ("dim_product", "POLICY_TYPE_DESC", "All types")]


def _odata_name(name: str) -> str:
    """A table or column name as a report link filter needs it: anything but letters, digits and _ as _xHHHH_."""
    return "".join(ch if ch.isalnum() or ch == "_" else f"_x{ord(ch):04X}_" for ch in name)


def _odata_value(v) -> str:
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    text = f"{float(v):.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def scope_parts(scope) -> list[tuple[str, str, str]]:
    """(table, column, value) for each part of SCOPE that is a real pick (not "All ...")."""
    parts = [p.strip() for p in str(scope or "").split(" | ")]
    if len(parts) != len(SCOPE_FIELDS):
        return []
    return [(t, c, v) for (t, c, everything), v in zip(SCOPE_FIELDS, parts) if v and v != everything]


def report_link(row: dict, base: str) -> str:
    """The report opened on this scenario: every slider, the price reaction and the segment it was saved on."""
    from urllib.parse import quote
    if not base:
        return ""
    terms = [(t, c, row.get(col) if col == "PRICE_CASE" else float(row.get(col) or 0))
             for col, (t, c) in LINK_FIELDS.items()]
    terms += scope_parts(row.get("SCOPE"))
    text = " and ".join(f"{_odata_name(t)}/{_odata_name(c)} eq {_odata_value(v)}" for t, c, v in terms)
    return base + ("&" if "?" in base else "?") + "filter=" + quote(text, safe="/_'")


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
        r["SCENARIO_ID"] = int(r["SCENARIO_ID"])
        plan = r.get("PLAN_ID")
        r["PLAN_ID"] = int(plan) if plan is not None and not pd.isna(plan) else r["SCENARIO_ID"]
        base = r.get("BASE_PLAN_ID")
        r["BASE_PLAN_ID"] = int(base) if base is not None and not pd.isna(base) else None
        r["KIND"] = "Saved"
    return rows


def set_fields(r: dict) -> set[str]:
    """The sliders a save sets: SET_FIELDS, or every slider when empty (saves made before 2026-12-06)."""
    raw = r.get("SET_FIELDS")
    if raw is None or (isinstance(raw, float) and pd.isna(raw)) or not str(raw).strip():
        return set(SETTABLE)
    return {f.strip() for f in str(raw).split(",") if f.strip() in SETTABLE}


def plan_entries(plan_id: int, plans: dict[int, list[dict]], before: float = float("inf"),
                 seen: frozenset = frozenset()) -> list[dict]:
    """A plan's saves in order: those of the plan it started from (made before it, recursively), then its own."""
    own = [e for e in plans.get(plan_id, []) if e["SCENARIO_ID"] < before]
    if not own or plan_id in seen:
        return own
    base = own[0].get("BASE_PLAN_ID")
    inherited = plan_entries(base, plans, min(before, plan_id), seen | {plan_id}) if base else []
    return inherited + own


def segments() -> pd.DataFrame:
    """The optimizer's segments (segment_id with its zone, class and type), as the report's slicers name them."""
    path = S.facts_dir / "fact_scenario_results.csv"
    cols = ["segment_id", "ZONE", "CLASS_DESC", "POLICY_TYPE_DESC"]
    return pd.read_csv(path, usecols=cols).drop_duplicates("segment_id")[cols].reset_index(drop=True)


def covers(scope, segs: pd.DataFrame) -> pd.Series:
    """Which segments a save's SCOPE covers: every part that is a real pick must match ("All ..." = any)."""
    mask = pd.Series(True, index=segs.index)
    parts = [p.strip() for p in str(scope or "").split(" | ")]
    if len(parts) != len(SCOPE_FIELDS):
        return mask                      # no selection recorded: the whole book (presets, old command-line saves)
    for (_, col, everything), v in zip(SCOPE_FIELDS, parts):
        if v and v != everything:
            mask &= segs[col] == v
    return mask


def _clean(r: dict) -> dict:
    for c in SLIDERS:
        r[c] = round(float(r.get(c) or 0), 4)
    r["PRICE_CASE"] = r.get("PRICE_CASE") or "base"
    return r


def build() -> None:
    grid, known = price_grid(), cases()
    segs = segments()
    rows, seg_rows, dropped, empty = [], [], [], []
    preset_rows = presets()
    if settings_db.configured():
        # the report reads dbo.vScenarios live (DirectQuery): it needs the presets and the same checks as here
        with settings_db.connect() as conn:
            settings_db.sync_scenario_rules(conn, [{**p, **{c: p.get(c, 0.0) for c in SLIDERS}} for p in preset_rows],
                                            grid, known, SLIDER_RANGES, CFG.get("save_url", ""))
    save_url = CFG.get("save_url", "")
    # presets: one value set for every segment
    for r in preset_rows:
        _clean(r)
        bad = problems(r, grid, known)
        if bad:
            dropped.append(f"Preset '{r['SCENARIO_NAME']}': " + "; ".join(bad))
            continue
        r.update({"SCENARIO_LABEL": r["SCENARIO_NAME"], "SAVED_AT": "", "SAVE_URL": save_url, "SAVES": 1,
                  "SEGMENTS": len(segs)})
        rows.append(r)
        if any(r[c] != NO_CHANGE[c] for c in SEGMENT_VALUES):
            seg_rows += [{"SCENARIO_KEY": r["SCENARIO_KEY"], "segment_id": s, **{c: r[c] for c in SEGMENT_VALUES}}
                         for s in segs["segment_id"]]
    # saved: group the saves into plans; within a plan the latest save covering a segment wins
    saves = []
    for r in saved():
        _clean(r)
        bad = problems(r, grid, known)
        if bad:
            dropped.append(f"Save #{r['SCENARIO_ID']} '{r['SCENARIO_NAME']}': " + "; ".join(bad))
        else:
            saves.append(r)
    plans: dict[int, list[dict]] = {}
    for r in sorted(saves, key=lambda x: x["SCENARIO_ID"]):
        plans.setdefault(r["PLAN_ID"], []).append(r)
    for plan_id, own in plans.items():
        entries = plan_entries(plan_id, plans)
        head = next((e for e in own if e["SCENARIO_ID"] == plan_id), own[0])
        last = entries[-1]
        key = f"S{plan_id}"
        values: dict[str, dict] = {}
        latest_seg = None        # a segment of the newest save: its values are the plan's "test" values
        for e in entries:
            sets = set_fields(e)
            seg_sets = [c for c in SEGMENT_VALUES if c in sets]
            if not seg_sets:
                continue
            hit = segs.loc[covers(e.get("SCOPE"), segs), "segment_id"]
            if hit.empty:
                empty.append(f"save #{e['SCENARIO_ID']} ({e.get('SCOPE')}) matches no segment")
            if not hit.empty:
                latest_seg = hit.iloc[0]
            for s in hit:
                v = values.setdefault(s, dict(NO_CHANGE))
                for c in seg_sets:
                    v[c] = e[c]
        seg_rows += [{"SCENARIO_KEY": key, "segment_id": s, **v} for s, v in values.items()]
        when = pd.to_datetime(last.get("SAVED_AT")) if last.get("SAVED_AT") else None
        status = head.get("STATUS") or "draft"
        scopes = list(dict.fromkeys(" | ".join(v for _, _, v in scope_parts(e.get("SCOPE"))) or "All"
                                    for e in entries))
        rows.append({
            # the plan's values (dim_scenario): the newest save's segment with everything merged in. The report shows
            # them on a selection the plan does not cover at all, to test the plan there (2026-12-06, user's choice)
            **(values[latest_seg] if latest_seg is not None else dict(NO_CHANGE)),
            "SCENARIO_KEY": key, "SCENARIO_NAME": head["SCENARIO_NAME"], "KIND": "Saved", "STATUS": status,
            "SCENARIO_LABEL": f"{head['SCENARIO_NAME']} (#{plan_id}"
                              f"{', ' + status if status != 'approved' else ''}"
                              f"{', ' + str(len(own)) + ' saves' if len(own) > 1 else ''})",
            "SCOPE": "; ".join(scopes), "NOTE": head.get("NOTE"), "SAVED_BY": last.get("SAVED_BY"),
            "SAVED_AT": when.strftime("%Y-%m-%d %H:%M") if when is not None else "", "SORT": 100 + plan_id,
            "SAVE_URL": save_url, "PLAN_ID": plan_id, "SAVES": len(own), "SEGMENTS": len(values)})
    if settings_db.configured():   # the live list (paginated report / APEX) opens each scenario with its link
        base = CFG.get("report_url", "")
        with settings_db.connect() as conn:
            settings_db.sync_scenario_links(conn, [
                (r["SCENARIO_KEY"], r.get("SCOPE") or "All",
                 report_link(r, base) if r.get("SAVES", 1) == 1 else "") for r in rows])
    # the Portfolio Plan (report page P1): one decision per segment, written as one more plan (portfolio_plan.py)
    pp_rows, pp_seg = portfolio_plan.build(segs, rows, seg_rows, covers, save_url)
    rows += pp_rows
    seg_rows += pp_seg
    out = pd.DataFrame(rows).reindex(columns=COLUMNS)
    path = S.dims_dir / "dim_scenario.csv"
    out.to_csv(path, index=False, encoding="utf-8")
    seg_path = S.dims_dir / "dim_scenario_segment.csv"
    pd.DataFrame(seg_rows).reindex(columns=SEGMENT_COLUMNS).to_csv(seg_path, index=False, encoding="utf-8")
    source = "dbo.Scenarios" if settings_db.configured() else LOCAL_FILE.name
    print(f"  {sum(out['KIND'] == 'Preset')} presets, {sum(out['KIND'] == 'Saved')} saved plans "
          f"from {len(saves)} saves ({source}); {len(seg_rows)} plan x segment rows")
    for d in dropped:
        print(f"  LEFT OUT {d}")
    for d in empty:
        print(f"  NOTE {d}")
    print(f"Wrote {path}, {seg_path.name}")


def plans_list() -> list[tuple[int, str]]:
    """(plan id, name) of the saved plans a save may go into (the save form's list)."""
    out = {}
    for r in sorted(saved(), key=lambda x: x["SCENARIO_ID"]):
        if r["PLAN_ID"] not in out or r["SCENARIO_ID"] == r["PLAN_ID"]:
            out[r["PLAN_ID"]] = r["SCENARIO_NAME"]
    return sorted(out.items())


def save(values: dict) -> tuple[int | None, list[str]]:
    """Checks and saves one scenario (the command line and save_service.py both use it), then rewrites
    dim_scenario.csv. values: SCENARIO_NAME, the slider columns, PRICE_CASE, SCOPE, NOTE, STATUS, SAVED_BY.
    Returns (new id, []) or (None, the problems)."""
    plan = values.get("PLAN_ID")
    if plan not in (None, ""):
        names = dict(plans_list())
        if int(plan) not in names:
            return None, [f"plan #{plan} does not exist (or is retired)"]
        # a save into a plan carries the plan's name, so the plan keeps one name
        values = {**values, "PLAN_ID": int(plan), "SCENARIO_NAME": names[int(plan)]}
    else:
        values = {**values, "PLAN_ID": None}
        base = values.get("BASE_PLAN_ID")
        if base not in (None, ""):
            if int(base) not in dict(plans_list()):
                return None, [f"plan #{base} to start from does not exist (or is retired)"]
            values["BASE_PLAN_ID"] = int(base)
        else:
            values["BASE_PLAN_ID"] = None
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
    if not args.name and args.plan is None:
        sys.exit("Give --name (a new plan) or --plan (a save into that plan).")
    values = {"SCENARIO_NAME": args.name, "PLAN_ID": args.plan, "PRICE_CHANGE": args.price, "COMMISSION_CHANGE": args.commission,
              "ADMIN_CHANGE": args.admin, "NB_GROWTH": args.nb_growth, "FREQUENCY_TREND": args.frequency,
              "CLAIMS_INFLATION": args.inflation, "PRICE_CASE": args.case, "SCOPE": args.scope, "NOTE": args.note,
              "STATUS": args.status}
    new_id, bad = save(values)
    if bad:
        sys.exit("Not saved: " + "; ".join(bad))
    print(f"Saved #{new_id}" + (f" into plan #{args.plan}." if args.plan is not None else f" '{args.name}' (new plan)."))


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
    a.add_argument("--name", default=None, help="name of a new plan")
    a.add_argument("--plan", type=int, default=None, help="save into this plan (its #id) instead of a new one")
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
    p = sub.add_parser("portfolio", help="the Portfolio Plan: choose a decision, approve or reopen (portfolio_plan.py)")
    p.add_argument("action", choices=["choose", "approve", "reopen"])
    p.add_argument("--scope", default="All zones | All classes | All types",
                   help="segments, as 'zone | class | type' ('All ...' = any)")
    p.add_argument("--decision", default=None, help="keep, optimal or whatif")
    p.add_argument("--key", default="", help="for whatif: the saved plan's key, e.g. S24")
    p.add_argument("--note", default="")
    args = ap.parse_args()

    def portfolio(a) -> None:
        if a.action == "choose":
            portfolio_plan.choose(a.scope, a.decision or "", a.key, a.note)
        elif a.action == "approve":
            build()                      # check against the latest decisions first
            portfolio_plan.approve()
        else:
            portfolio_plan.reopen()
        build()

    {"add": add, "list": lambda _: show(), "retire": retire, "portfolio": portfolio}.get(
        args.cmd, lambda _: build())(args)


if __name__ == "__main__":
    main()
