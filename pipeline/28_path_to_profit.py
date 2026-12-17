"""
pipeline/28_path_to_profit.py
=============================
Path to Profitability (report page P2, docs/PATH_TO_PROFITABILITY.md): the company's own non-price actions that close
what the Portfolio Plan (P1, plan "PP") leaves. The product never sizes an action to fill the gap and has no default
sizes: an action counts only with a size the company entered (or, later, a data check measured).

Input (the company's; an APEX page later, a file until then): <data>/ptp_actions.csv
    PRIORITY      order in which actions are applied (1 first); each works on what the ones above left
    NAME, OWNER   what and who
    SCOPE         segments, "zone | class | type" as the What-If save writes it ("All ..." = any)
    ITEM          what it changes: frequency | severity | premium | expense
    CHANGE        the change, e.g. -0.05 = 5% fewer claims (frequency) or 5% lower cost (severity); empty = not sized
    START_MONTH   month of the plan year it starts (1-12); it counts only from then (written basis)
    BASIS         data (a data check measured it) | assumption (the company's own estimate)
    NOTE, ENTERED_BY, ENTERED_AT
Add one with
    python pipeline/28_path_to_profit.py add --name "Garage network" --owner "Motor claims" --item severity
        --change -0.03 --start 6 --scope "All zones | Motor Private | All types" [--basis assumption]

Writes <facts>/fact_ptp_actions.csv: one row per action and segment it covers (so the report can apply each action to
its own segments), with PHASE (quick win / medium term / long term from START_MONTH and [portfolio_plan] quick_to,
medium_to), SIZED and CHECK. The file always has its columns, also when the company has entered no action yet.
"""
from __future__ import annotations

import argparse
import getpass
import sys
from datetime import datetime
from importlib import import_module

import pandas as pd

from settings import S

CFG = S.config.get("portfolio_plan", {})
INPUT = S.input_root / "ptp_actions.csv"
IN_COLUMNS = ["PRIORITY", "NAME", "OWNER", "SCOPE", "ITEM", "CHANGE", "START_MONTH", "BASIS", "NOTE", "ENTERED_BY",
              "ENTERED_AT"]
ITEMS = {"frequency": "Claims frequency", "severity": "Claims severity", "premium": "Premium", "expense": "Expenses"}
OUT_COLUMNS = ["ACTION_ID", "PRIORITY", "NAME", "OWNER", "SCOPE", "ITEM", "ITEM_LABEL", "CHANGE", "START_MONTH",
               "PHASE", "PHASE_SORT", "BASIS", "BASIS_LABEL", "SIZED", "CHECK", "NOTE", "ENTERED_BY", "ENTERED_AT",
               "segment_id"]


def phase(start: int) -> tuple[str, int]:
    quick, medium = int(CFG.get("quick_to", 3)), int(CFG.get("medium_to", 6))
    if start <= quick:
        return "Quick win", 1
    if start <= medium:
        return "Medium term", 2
    return "Long term", 3


def build() -> None:
    scen = import_module("27_scenarios")
    segs = scen.segments()
    raw = pd.read_csv(INPUT, dtype=str).fillna("") if INPUT.exists() else pd.DataFrame(columns=IN_COLUMNS)
    rows = []
    for i, a in raw.reset_index(drop=True).iterrows():
        checks = []
        item = a["ITEM"].strip().lower()
        if item not in ITEMS:
            print(f"  LEFT OUT action '{a['NAME']}': item '{a['ITEM']}' is not one of {', '.join(ITEMS)}")
            continue
        try:
            start = int(float(a["START_MONTH"] or 1))
        except ValueError:
            start = 1
            checks.append("start month not a number: month 1 used")
        start = min(max(start, 1), 12)
        change = pd.to_numeric(a["CHANGE"], errors="coerce")
        sized = pd.notna(change)
        if sized and not -0.9 <= float(change) <= 0.9:
            checks.append(f"change {float(change):+.2%} outside -90% to +90%: not counted")
            sized = False
        if not sized and not checks:
            checks.append("Not sized yet: counts as zero until the owner enters a size")
        basis = a["BASIS"].strip().lower() or "assumption"
        hit = segs.loc[scen.covers(a["SCOPE"], segs), "segment_id"]
        if hit.empty:
            print(f"  LEFT OUT action '{a['NAME']}': its scope '{a['SCOPE']}' matches no segment")
            continue
        ph, ph_sort = phase(start)
        base = {"ACTION_ID": i + 1, "PRIORITY": int(float(a["PRIORITY"] or i + 1)), "NAME": a["NAME"],
                "OWNER": a["OWNER"], "SCOPE": a["SCOPE"] or "All", "ITEM": item, "ITEM_LABEL": ITEMS[item],
                "CHANGE": float(change) if sized else None, "START_MONTH": start, "PHASE": ph, "PHASE_SORT": ph_sort,
                "BASIS": "data" if basis == "data" else "assumption",
                "BASIS_LABEL": "Backed by data" if basis == "data" else ("Company assumption" if sized else "Not sized yet"),
                "SIZED": bool(sized), "CHECK": "; ".join(checks), "NOTE": a["NOTE"], "ENTERED_BY": a["ENTERED_BY"],
                "ENTERED_AT": a["ENTERED_AT"]}
        rows += [{**base, "segment_id": s} for s in hit]
    out = pd.DataFrame(rows).reindex(columns=OUT_COLUMNS)
    path = S.facts_dir / "fact_ptp_actions.csv"
    out.to_csv(path, index=False, encoding="utf-8")
    n = out["ACTION_ID"].nunique() if len(out) else 0
    sized = out.drop_duplicates("ACTION_ID")["SIZED"].sum() if len(out) else 0
    print(f"  {n} company action(s), {int(sized)} sized ({INPUT.name if INPUT.exists() else 'no ' + INPUT.name + ' yet'})")
    print(f"Wrote {path}")


def add(args) -> None:
    if args.item.lower() not in ITEMS:
        sys.exit(f"--item must be one of {', '.join(ITEMS)}")
    old = pd.read_csv(INPUT, dtype=str) if INPUT.exists() else pd.DataFrame(columns=IN_COLUMNS)
    row = {"PRIORITY": args.priority or len(old) + 1, "NAME": args.name, "OWNER": args.owner, "SCOPE": args.scope,
           "ITEM": args.item.lower(), "CHANGE": "" if args.change is None else args.change, "START_MONTH": args.start,
           "BASIS": args.basis, "NOTE": args.note, "ENTERED_BY": getpass.getuser(),
           "ENTERED_AT": datetime.now().isoformat(timespec="seconds")}
    pd.concat([old, pd.DataFrame([row])], ignore_index=True).reindex(columns=IN_COLUMNS).to_csv(
        INPUT, index=False, encoding="utf-8")
    print(f"Added action '{args.name}'.")
    build()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("add", help="add a company action")
    a.add_argument("--name", required=True)
    a.add_argument("--owner", default="")
    a.add_argument("--scope", default="All zones | All classes | All types")
    a.add_argument("--item", required=True, help="frequency, severity, premium or expense")
    a.add_argument("--change", type=float, default=None, help="e.g. -0.05; leave out = not sized yet")
    a.add_argument("--start", type=int, default=1, help="start month of the plan year (1-12)")
    a.add_argument("--basis", default="assumption", choices=["data", "assumption"])
    a.add_argument("--priority", type=int, default=None)
    a.add_argument("--note", default="")
    args = ap.parse_args()
    add(args) if args.cmd == "add" else build()


if __name__ == "__main__":
    main()
