"""
pipeline/portfolio_plan.py
==========================
The Portfolio Plan (report page P1, docs/PATH_TO_PROFITABILITY.md): one price decision per segment of the optimizer,

    Keep      no change: the segment's no-change forecast
    Optimal   the optimizer's price for the segment (fact_optimal_scenarios, base price reaction)
    What-If   the values a saved What-If plan holds for that segment (dim_scenario_segment)

added up into one plan. The plan is written as one more scenario (SCENARIO_KEY "PP", KIND "Portfolio") into
dim_scenario.csv and dim_scenario_segment.csv, so every page that prices a picked plan (What-If, Safe Zone, Path to
Profitability) prices it the same way, segment by segment. Step 27 calls build() before it writes those two files.

Where the decisions come from (the company's input; an APEX page later):
    With [results_db]: dbo.PortfolioPlan / dbo.PortfolioPlanPick (settings_db.py), written by the page's Save plan
    button through the save service (2026-12-17). VERSION_NO 0 is the company's one draft: the page starts from it
    (fact_portfolio_plan.csv). The latest SUBMITTED version is the plan "PP" that Path to Profitability uses; until a
    version is submitted, PP keeps every segment at the default.
    Without [results_db], a file (draft and plan are the same):
    <data>/portfolio_plan.csv   SCOPE, DECISION, SCENARIO_KEY, NOTE, SAVED_BY, SAVED_AT
        SCOPE         "zone | class | type" as the What-If save writes it ("All ..." = any); later rows win
        DECISION      keep | optimal | whatif
        SCENARIO_KEY  for whatif: the saved plan's key in dim_scenario (S24 = plan #24)
    Segments no row covers take [portfolio_plan] default_decision (config.toml).

Rules (design W2, W3, D4 in docs/PATH_TO_PROFITABILITY.md):
  * One price source per segment: a segment never takes two.
  * From a What-If plan only the company's own decisions count (price, commission, admin, new-business growth). Its
    market and claims assumptions (frequency trend, claims inflation, price reaction) are not actions: they are left at
    the forecast and the segment is flagged, so a claims gain nobody owns is never counted.
  * Approving the plan (27_scenarios.py portfolio approve) freezes the Optimal prices with the date and the data
    cut-off (<data>/portfolio_plan_approved.csv). Until then the plan is a draft and follows the latest optimizer run.
  * A What-If plan that is still a draft blocks approval.

Writes <facts>/fact_portfolio_plan.csv: one row per segment with the decision, its source, the values used and the
check the page shows.

For the segment picker (one choice among ALL What-If plans made for a segment, not only the newest), it also writes
<facts>/fact_whatif_plan_option.csv (one row per segment and plan, OPTION_NO 2, 3, ... newest first) and one more
plan per What-If plan, PW_<key> (KIND "Portfolio"), holding only that plan's decisions for its own segments, so the
report prices every option the way it prices PW. A plan that only moves assumptions offers no option.
"""
from __future__ import annotations

import getpass
from datetime import datetime

import pandas as pd

import settings_db
from settings import S

KEY = "PP"
CFG = S.config.get("portfolio_plan", {})
CHOICES_FILE = S.input_root / CFG.get("choices_file", "portfolio_plan.csv")
APPROVED_FILE = S.input_root / CFG.get("approved_file", "portfolio_plan_approved.csv")
CHOICE_COLUMNS = ["SCOPE", "DECISION", "SCENARIO_KEY", "NOTE", "SAVED_BY", "SAVED_AT"]
DECISIONS = {"keep": "Keep", "optimal": "Optimal", "whatif": "What-If"}
# the What-If plan's values that are the company's own decisions, and those that are assumptions about the market
ACTIONS = ["PRICE_CHANGE", "COMMISSION_CHANGE", "ADMIN_CHANGE", "NB_GROWTH"]
ASSUMPTIONS = {"FREQUENCY_TREND": "claims frequency", "CLAIMS_INFLATION": "claims inflation"}
OUT_COLUMNS = ["segment_id", "ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "DECISION", "SOURCE_KEY", "SOURCE_LABEL",
               "SOURCE_STATUS", *ACTIONS, "OPTIMAL_PRICE_CHANGE", "NOCHANGE_COMBINED_RATIO",
               "OPTIMAL_COMBINED_RATIO", "CHECK", "CHECK_LEVEL", "CHECK_SORT", "PLAN_STATUS", "APPROVED_BY",
               "APPROVED_AT", "APPROVED_DATA_CUTOFF", "WHATIF_KEY", "WHATIF_LABEL"]
# the page's choice grid (P1): every segment priced at each choice, as two more plans next to "No change" (P1), so the
# report adds up the picked choice per segment without running the engine per click
KEY_OPTIMAL, KEY_WHATIF = "PO", "PW"


def _choices(version: int | None = 0) -> pd.DataFrame:
    """The company's choices: with [results_db] those of one plan version (0 = the draft, None = none), else the file."""
    if settings_db.configured():
        picks = {}
        if version is not None:
            with settings_db.connect() as conn:
                picks = settings_db.plan_picks(conn, version)
        df = pd.DataFrame([{"SCOPE": sid, "DECISION": d, "SCENARIO_KEY": k, "NOTE": "", "SAVED_BY": "", "SAVED_AT": ""}
                           for sid, (d, k) in picks.items()], columns=CHOICE_COLUMNS)
    elif not CHOICES_FILE.exists():
        return pd.DataFrame(columns=CHOICE_COLUMNS)
    else:
        df = pd.read_csv(CHOICES_FILE, dtype=str).fillna("")
    df["DECISION"] = df["DECISION"].str.strip().str.lower()
    bad = df[~df["DECISION"].isin(DECISIONS)]
    for _, r in bad.iterrows():
        print(f"  PORTFOLIO PLAN: left out choice '{r['DECISION']}' for {r['SCOPE']} (use keep, optimal or whatif)")
    return df[df["DECISION"].isin(DECISIONS)].reset_index(drop=True)


def _optimal() -> pd.DataFrame:
    """The optimizer's base-case price per segment, frozen at approval when the plan is approved."""
    df = pd.read_csv(S.facts_dir / "fact_optimal_scenarios.csv")
    base = df[df["sensitivity_case"] == "base"].set_index("segment_id")
    out = pd.DataFrame({"OPTIMAL_PRICE_CHANGE": base["optimal_premium_change"].round(4),
                        "NOCHANGE_COMBINED_RATIO": base["nochange_combined_ratio"],
                        "OPTIMAL_COMBINED_RATIO": base["combined_ratio"]})
    approved = _approved()
    if approved is not None:
        frozen = approved.set_index("segment_id")["OPTIMAL_PRICE_CHANGE"]
        out.loc[out.index.isin(frozen.index), "OPTIMAL_PRICE_CHANGE"] = frozen
    return out


def _approved() -> pd.DataFrame | None:
    return pd.read_csv(APPROVED_FILE) if APPROVED_FILE.exists() else None


def _target() -> float:
    return float(S.config["business"]["target_combined_ratio"])


def _whatif_options(plan_rows: list[dict], seg_rows: list[dict], n_segments: int) -> dict[str, list[str]]:
    """Per segment, every What-If plan made for it, newest first: a saved plan whose selection names the segment (a
    plan saved on the whole portfolio is not a segment's What-If) and that changes one of the company's own decisions
    (price, commission, general expenses, new business) there. A plan that only moves assumptions is no decision."""
    saved = {r["SCENARIO_KEY"]: (r.get("SAVED_AT") or "", r.get("PLAN_ID") or 0) for r in plan_rows
             if r.get("KIND") == "Saved" and int(r.get("SEGMENTS") or 0) < n_segments}
    found: dict[str, list[str]] = {}
    for v in seg_rows:
        key = v["SCENARIO_KEY"]
        if key in saved and any(abs(float(v.get(a) or 0)) > 1e-9 for a in ACTIONS):
            found.setdefault(v["segment_id"], []).append(key)
    return {sid: sorted(set(keys), key=lambda k: saved[k], reverse=True) for sid, keys in found.items()}


def _whatif_candidates(plan_rows: list[dict], seg_rows: list[dict], n_segments: int) -> dict[str, str]:
    """Per segment, the What-If plan made for it that the page offers first: the newest one."""
    return {sid: keys[0] for sid, keys in _whatif_options(plan_rows, seg_rows, n_segments).items()}


def option_key(plan_key: str) -> str:
    """The key of a What-If plan's decisions-only copy (the plan S38 -> PW_S38)."""
    return f"{KEY_WHATIF}_{plan_key}"


def whatif_options(segs: pd.DataFrame, plan_rows: list[dict], seg_rows: list[dict]) -> tuple[pd.DataFrame, list[dict], list[dict]]:
    """Every What-If plan a segment can pick on the segment picker, one row per segment and plan, with OPTION_NO 2, 3, ...
    newest first (0 = Keep, 1 = Optimal on the page). Each plan is also written as one more plan, PW_<key>, holding
    only its decisions for the segments it was made for (its assumptions left at the forecast, as for PW), so the
    report prices it the same way as PW. Writes <facts>/fact_whatif_plan_option.csv."""
    options = _whatif_options(plan_rows, seg_rows, len(segs))
    plans = {r["SCENARIO_KEY"]: r for r in plan_rows}
    seg_values = {(r["SCENARIO_KEY"], r["segment_id"]): r for r in seg_rows}
    names = segs.set_index("segment_id")
    rows, dim, seg = [], {}, []
    zero = {"FREQUENCY_TREND": 0.0, "CLAIMS_INFLATION": 0.0, "PRICE_CASE": "base"}
    for sid, keys in options.items():
        if sid not in names.index:
            continue
        for n, key in enumerate(keys):
            p, v = plans[key], seg_values[(key, sid)]
            label = f"#{int(p['PLAN_ID'])} {p.get('SCENARIO_NAME') or ''}".strip() if p.get("PLAN_ID") else key
            moved = [f"{name} {float(v[col]):+.2%}" for col, name in ASSUMPTIONS.items() if abs(float(v[col] or 0)) > 1e-9]
            if (v.get("PRICE_CASE") or "base") != "base":
                moved.append(f"price reaction '{v['PRICE_CASE']}'")
            ok = option_key(key)
            rows.append({"segment_id": sid, "ZONE": names.at[sid, "ZONE"], "CLASS_DESC": names.at[sid, "CLASS_DESC"],
                         "POLICY_TYPE_DESC": names.at[sid, "POLICY_TYPE_DESC"], "OPTION_NO": n + 2,
                         "OPTION_KEY": ok, "PLAN_KEY": key, "PLAN_ID": p.get("PLAN_ID"), "PLAN_LABEL": label,
                         "SAVED_BY": p.get("SAVED_BY") or "", "SAVED_AT": p.get("SAVED_AT") or "",
                         "PLAN_STATUS": p.get("STATUS") or "draft", "IS_NEWEST": n == 0,
                         **{a: float(v[a] or 0) for a in ACTIONS},
                         "ASSUMPTIONS_LEFT_OUT": ", ".join(moved), "PLANS_FOR_SEGMENT": len(keys)})
            seg.append({"SCENARIO_KEY": ok, "segment_id": sid, **{a: float(v[a] or 0) for a in ACTIONS}, **zero})
            if ok not in dim:
                dim[ok] = {"SCENARIO_KEY": ok, "SCENARIO_NAME": f"Portfolio choice: What-If {label}",
                           "SCENARIO_LABEL": f"Portfolio choice: What-If {label}", "KIND": "Portfolio",
                           "STATUS": p.get("STATUS") or "draft", "PRICE_CHANGE": 0.0, "COMMISSION_CHANGE": 0.0,
                           "ADMIN_CHANGE": 0.0, "NB_GROWTH": 0.0, **zero, "SCOPE": p.get("SCOPE") or "",
                           "NOTE": f"The What-If plan {label}, decisions only (its assumptions left at the forecast)",
                           "SAVED_BY": p.get("SAVED_BY") or "", "SAVED_AT": p.get("SAVED_AT") or "", "SORT": 53,
                           "SAVE_URL": p.get("SAVE_URL") or "", "PLAN_ID": None, "SAVES": 1, "SEGMENTS": 0}
            dim[ok]["SEGMENTS"] += 1
    cols = ["segment_id", "ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "OPTION_NO", "OPTION_KEY", "PLAN_KEY", "PLAN_ID",
            "PLAN_LABEL", "SAVED_BY", "SAVED_AT", "PLAN_STATUS", "IS_NEWEST", *ACTIONS, "ASSUMPTIONS_LEFT_OUT",
            "PLANS_FOR_SEGMENT"]
    out = pd.DataFrame(rows).reindex(columns=cols).sort_values(["segment_id", "OPTION_NO"])
    out.to_csv(S.facts_dir / "fact_whatif_plan_option.csv", index=False, encoding="utf-8")
    most = out.groupby("segment_id").size().max() if len(out) else 0
    print(f"  What-If plan options: {len(out)} for {out['segment_id'].nunique()} segment(s), "
          f"{len(dim)} plan(s), up to {most} on one segment")
    return out, list(dim.values()), seg


def decide(segs: pd.DataFrame, plan_rows: list[dict], seg_rows: list[dict], covers,
           choices: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per segment: the decision, its source and the values the plan uses (choices: the draft by default)."""
    choices = _choices() if choices is None else choices
    default = str(CFG.get("default_decision", "optimal")).lower()
    opt = _optimal()
    plans = {r["SCENARIO_KEY"]: r for r in plan_rows}
    seg_values = {(r["SCENARIO_KEY"], r["segment_id"]): r for r in seg_rows}
    target = _target()
    candidates = _whatif_candidates(plan_rows, seg_rows, len(segs))

    dec = pd.DataFrame({"segment_id": segs["segment_id"], "DECISION": default, "SOURCE_KEY": "", "NOTE": ""})
    for _, c in choices.iterrows():
        hit = covers(c["SCOPE"], segs)
        dec.loc[hit.values, "DECISION"] = c["DECISION"]
        dec.loc[hit.values, "SOURCE_KEY"] = c["SCENARIO_KEY"].strip() if c["DECISION"] == "whatif" else ""

    rows = []
    for (_, s), (_, d) in zip(segs.iterrows(), dec.iterrows()):
        sid = s["segment_id"]
        o = opt.loc[sid] if sid in opt.index else None
        r = {"segment_id": sid, "ZONE": s["ZONE"], "CLASS_DESC": s["CLASS_DESC"],
             "POLICY_TYPE_DESC": s["POLICY_TYPE_DESC"], **{a: 0.0 for a in ACTIONS},
             "OPTIMAL_PRICE_CHANGE": None if o is None else o["OPTIMAL_PRICE_CHANGE"],
             "NOCHANGE_COMBINED_RATIO": None if o is None else o["NOCHANGE_COMBINED_RATIO"],
             "OPTIMAL_COMBINED_RATIO": None if o is None else o["OPTIMAL_COMBINED_RATIO"],
             "SOURCE_KEY": "", "SOURCE_LABEL": "", "SOURCE_STATUS": "", "CHECK": "", "CHECK_LEVEL": "ok"}
        kind = d["DECISION"]
        checks: list[tuple[str, str]] = []
        if kind == "whatif":
            key = d["SOURCE_KEY"]
            plan, vals = plans.get(key), seg_values.get((key, sid))
            if plan is None or vals is None:
                checks.append(("warn", f"What-If plan {key or '(none given)'} has no values for this segment: kept"))
                kind = "keep"
            else:
                r.update({a: float(vals[a]) for a in ACTIONS})
                r.update({"SOURCE_KEY": key, "SOURCE_LABEL": plan.get("SCENARIO_LABEL") or key,
                          "SOURCE_STATUS": plan.get("STATUS") or "draft"})
                moved = [f"{name} {float(vals[col]):+.2%}" for col, name in ASSUMPTIONS.items()
                         if abs(float(vals[col] or 0)) > 1e-9]
                if (vals.get("PRICE_CASE") or "base") != "base":
                    moved.append(f"price reaction '{vals['PRICE_CASE']}'")
                if r["SOURCE_STATUS"] != "approved":
                    checks.append(("block", "Draft What-If plan: blocks approval"))
                if moved:
                    checks.append(("warn", "Assumption in the What-If plan not counted: " + ", ".join(moved)))
                if o is not None and r["PRICE_CHANGE"] > o["OPTIMAL_PRICE_CHANGE"] + 1e-9:
                    checks.append(("warn", f"Price {r['PRICE_CHANGE']:+.2%} is above the optimal "
                                           f"{o['OPTIMAL_PRICE_CHANGE']:+.2%}: the model expects less profit"))
        if kind == "optimal":
            if o is None:
                checks.append(("warn", "No optimal price for this segment: kept"))
                kind = "keep"
            else:
                r["PRICE_CHANGE"] = float(o["OPTIMAL_PRICE_CHANGE"])
                r["SOURCE_LABEL"] = "Optimal price"
                if o["OPTIMAL_COMBINED_RATIO"] > target + 1e-9:
                    checks.append(("warn", "Still above target at the optimal price"))
        if kind == "keep":
            r["SOURCE_LABEL"] = r["SOURCE_LABEL"] or "No change"
            if o is not None and o["NOCHANGE_COMBINED_RATIO"] > target + 1e-9:
                checks.append(("warn", "Kept, but above target"))
        r["DECISION"] = DECISIONS[kind]
        wk = r["SOURCE_KEY"] if kind == "whatif" else candidates.get(sid, "")
        p = plans.get(wk) or {}
        r["WHATIF_KEY"] = wk
        r["WHATIF_LABEL"] = (f"#{int(p['PLAN_ID'])} {p.get('SCENARIO_NAME') or ''}".strip() if p.get("PLAN_ID")
                             else wk) if wk else ""
        r["_WHATIF_VALUES"] = seg_values.get((wk, sid)) if wk else None
        level = "block" if any(l == "block" for l, _ in checks) else "warn" if checks else "ok"
        r.update({"CHECK": "; ".join(t for _, t in checks), "CHECK_LEVEL": level,
                  "CHECK_SORT": {"block": 1, "warn": 2, "ok": 3}[level]})
        rows.append(r)
    return pd.DataFrame(rows)


def build(segs: pd.DataFrame, plan_rows: list[dict], seg_rows: list[dict], covers, save_url: str = "") -> tuple[list[dict], list[dict]]:
    """The plan's dim_scenario row and its dim_scenario_segment rows; writes fact_portfolio_plan.csv."""
    df = decide(segs, plan_rows, seg_rows, covers)
    approved = _approved()
    blocks = int((df["CHECK_LEVEL"] == "block").sum())
    status = "approved" if approved is not None and blocks == 0 else "draft"
    a = approved.iloc[0] if approved is not None and len(approved) else None
    df["PLAN_STATUS"] = status
    df["APPROVED_BY"] = "" if a is None else a["APPROVED_BY"]
    df["APPROVED_AT"] = "" if a is None else a["APPROVED_AT"]
    df["APPROVED_DATA_CUTOFF"] = "" if a is None else a["APPROVED_DATA_CUTOFF"]
    df.reindex(columns=OUT_COLUMNS).to_csv(S.facts_dir / "fact_portfolio_plan.csv", index=False, encoding="utf-8")

    # the plan PP: the latest submitted version (with [results_db]); the page's start above is the draft
    version, sub = None, None
    if settings_db.configured():
        with settings_db.connect() as conn:
            version = settings_db.latest_submitted(conn)
            sub = settings_db.plan_header(conn, version) if version is not None else None
        pp = decide(segs, plan_rows, seg_rows, covers, _choices(version))
        name = (f"Portfolio plan v{version}" if sub else "Portfolio plan (nothing submitted yet)")
        print(f"  Portfolio plan PP: " + (f"v{version}, submitted {sub['SAVED_AT']} by {sub['SAVED_BY']}" if sub
                                          else "no version submitted yet, every segment at the default"))
    else:
        pp, name = df, "Portfolio plan"

    counts = pp["DECISION"].value_counts()
    summary = ", ".join(f"{counts.get(v, 0)} {v}" for v in DECISIONS.values())
    row = {"SCENARIO_KEY": KEY, "SCENARIO_NAME": name, "KIND": "Portfolio", "STATUS": status,
           "SCENARIO_LABEL": name + ("" if status == "approved" or settings_db.configured() else " (draft)"),
           "PRICE_CHANGE": 0.0, "COMMISSION_CHANGE": 0.0, "ADMIN_CHANGE": 0.0, "NB_GROWTH": 0.0,
           "FREQUENCY_TREND": 0.0, "CLAIMS_INFLATION": 0.0, "PRICE_CASE": "base", "SCOPE": "All",
           "NOTE": f"One decision per segment: {summary}",
           "SAVED_BY": sub["SAVED_BY"] if sub else "" if a is None else a["APPROVED_BY"],
           "SAVED_AT": sub["SAVED_AT"] if sub else "" if a is None else a["APPROVED_AT"],
           "SORT": 50, "SAVE_URL": save_url, "PLAN_ID": None, "SAVES": 1, "SEGMENTS": len(df)}
    seg = [{"SCENARIO_KEY": KEY, "segment_id": r["segment_id"], **{c: float(r[c]) for c in ACTIONS},
            "FREQUENCY_TREND": 0.0, "CLAIMS_INFLATION": 0.0, "PRICE_CASE": "base"} for _, r in pp.iterrows()]
    # the choice grid's plans: every segment at its optimal price (PO) and at its own What-If (PW; actions only, the
    # plan's assumptions left at the forecast; no change where a segment has no What-If of its own)
    opt = _optimal()
    grid = {"KIND": "Portfolio", "STATUS": "draft", "PRICE_CHANGE": 0.0, "COMMISSION_CHANGE": 0.0,
            "ADMIN_CHANGE": 0.0, "NB_GROWTH": 0.0, "FREQUENCY_TREND": 0.0, "CLAIMS_INFLATION": 0.0,
            "PRICE_CASE": "base", "SCOPE": "All", "SAVED_BY": "", "SAVED_AT": "", "SAVE_URL": save_url,
            "PLAN_ID": None, "SAVES": 1, "SEGMENTS": len(df)}
    extra = [{**grid, "SCENARIO_KEY": KEY_OPTIMAL, "SCENARIO_NAME": "Portfolio choice: Optimal",
              "SCENARIO_LABEL": "Portfolio choice: Optimal", "NOTE": "Every segment at its optimal price", "SORT": 51},
             {**grid, "SCENARIO_KEY": KEY_WHATIF, "SCENARIO_NAME": "Portfolio choice: own What-If",
              "SCENARIO_LABEL": "Portfolio choice: own What-If", "SORT": 52,
              "NOTE": "Every segment at the What-If plan made for it (decisions only)"}]
    zero = {"FREQUENCY_TREND": 0.0, "CLAIMS_INFLATION": 0.0, "PRICE_CASE": "base"}
    for _, r in df.iterrows():
        o = float(opt.loc[r["segment_id"], "OPTIMAL_PRICE_CHANGE"]) if r["segment_id"] in opt.index else 0.0
        seg.append({"SCENARIO_KEY": KEY_OPTIMAL, "segment_id": r["segment_id"], **{c: 0.0 for c in ACTIONS},
                    "PRICE_CHANGE": o, **zero})
        v = r["_WHATIF_VALUES"]
        seg.append({"SCENARIO_KEY": KEY_WHATIF, "segment_id": r["segment_id"],
                    **{c: float(v[c]) if v is not None else 0.0 for c in ACTIONS}, **zero})
    print(f"  Portfolio plan ({status}): {summary}; {blocks} segment(s) block approval, "
          f"{int((df['CHECK_LEVEL'] == 'warn').sum())} with a warning")
    # the segment picker: every What-If plan made for a segment, not only the newest (PW_<key>, decisions only)
    _, opt_rows, opt_seg = whatif_options(segs, plan_rows, seg_rows)
    return [row, *extra, *opt_rows], seg + opt_seg


def approve(by: str | None = None) -> None:
    """Freezes the plan's Optimal prices (and the data cut-off) so later optimizer runs don't move it."""
    plan = pd.read_csv(S.facts_dir / "fact_portfolio_plan.csv")
    blocks = plan[plan["CHECK_LEVEL"] == "block"]
    if len(blocks):
        raise SystemExit(f"Not approved: {len(blocks)} segment(s) use a draft What-If plan "
                         f"({', '.join(sorted(set(blocks['SOURCE_KEY'])))}). Approve those plans or change the decision.")
    cutoff = pd.read_csv(S.dims_dir / "dim_report_window.csv")["DATA_CUTOFF"].iloc[0]
    out = plan[["segment_id", "OPTIMAL_PRICE_CHANGE"]].copy()
    out["APPROVED_BY"] = by or getpass.getuser()
    out["APPROVED_AT"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    out["APPROVED_DATA_CUTOFF"] = cutoff
    out.to_csv(APPROVED_FILE, index=False, encoding="utf-8")
    print(f"Portfolio plan approved: Optimal prices of {len(out)} segments frozen (data to {cutoff}).")


def reopen() -> None:
    """Back to draft: the plan follows the latest optimizer run again."""
    if APPROVED_FILE.exists():
        APPROVED_FILE.unlink()
    print("Portfolio plan is a draft again.")


def choose(scope: str, decision: str, key: str = "", note: str = "", by: str | None = None) -> None:
    """Adds one decision to the choices file (a later row wins over an earlier one for the same segments)."""
    decision = decision.lower()
    if decision not in DECISIONS:
        raise SystemExit(f"decision must be one of {', '.join(DECISIONS)}")
    if decision == "whatif" and not key:
        raise SystemExit("a whatif decision needs --key, the saved plan's key (e.g. S24)")
    old = pd.read_csv(CHOICES_FILE, dtype=str) if CHOICES_FILE.exists() else pd.DataFrame(columns=CHOICE_COLUMNS)
    row = {"SCOPE": scope, "DECISION": decision, "SCENARIO_KEY": key if decision == "whatif" else "", "NOTE": note,
           "SAVED_BY": by or getpass.getuser(), "SAVED_AT": datetime.now().isoformat(timespec="seconds")}
    pd.concat([old, pd.DataFrame([row])], ignore_index=True).reindex(columns=CHOICE_COLUMNS).to_csv(
        CHOICES_FILE, index=False, encoding="utf-8")
    print(f"Portfolio plan: {DECISIONS[decision]} for {scope}" + (f" ({key})" if key else ""))
