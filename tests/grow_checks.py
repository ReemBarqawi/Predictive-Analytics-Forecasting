"""
P1-9 "Grow" checks on one optimizer run (step 09's fact_optimal_scenarios.csv and fact_scenario_results.csv).

Each check states a rule of the Grow design (docs/IMPROVEMENT_PLAN_V2.md section 6h) and tests it on every row the run
priced. Used by tests/grow_backtest.py (Oracle results, price-sensitive customers forced) and usable on any run:

    .venv/Scripts/python.exe tests/grow_checks.py data/real/02_facts

A run in which no segment takes a decrease passes the rules trivially; grow_backtest.py therefore also requires that
Grow happened, so the rules are tested on real decreases.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

EPS = 1e-9
KEY = ["BOOK", "segment_id", "sensitivity_case"]


def _settings(cfg: dict) -> dict:
    o, p = cfg["optimizer"], cfg.get("pricing", {})
    return {"target": float(cfg["business"]["target_combined_ratio"]),
            "headroom": float(p.get("decrease_headroom", 0.05)),
            "min": None,          # 2026-12-14: the grid's bottom comes from the data (the run's own grid, below)
            "allow": bool(p.get("allow_decreases", False))}


def load(facts: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame | None]:
    opt = pd.read_csv(facts / "fact_optimal_scenarios.csv")
    res = pd.read_csv(facts / "fact_scenario_results.csv", usecols=[
        "BOOK", "segment_id", "sensitivity_case", "premium_change", "underwriting_profit", "profit_change",
        "combined_ratio", "is_feasible", "pass_retention", "nochange_combined_ratio"])
    ver = facts / "fact_decrease_verdict.csv"
    return opt, res, (pd.read_csv(ver) if ver.exists() else None)


def run_checks(facts: Path, cfg: dict, require_grow: bool = True) -> list[tuple[str, bool, str]]:
    """[(check, passed, detail)] for one run's facts folder; cfg is the merged config the run used."""
    s = _settings(cfg)
    opt, res, verdict = load(facts)
    res = res.assign(PRICE=res["premium_change"].round(4))
    s["min"] = float(res["premium_change"].min())
    opt = opt.assign(PRICE=opt["optimal_premium_change"].round(4))
    at = opt.merge(res.drop(columns=["nochange_combined_ratio"]), on=KEY + ["PRICE"], how="left", suffixes=("", "_own"))
    out: list[tuple[str, bool, str]] = []

    def add(name, bad, total, show=None):
        detail = f"{total - len(bad)} of {total} rows"
        if len(bad):
            detail += "; first: " + "; ".join(f"{r.BOOK} {r.segment_id} ({r.sensitivity_case}) {r.optimal_premium_change:+.2%}"
                                              for r in bad.head(3).itertuples())
        out.append((name, len(bad) == 0, detail if show is None else show))

    dec = at[at["optimal_premium_change"] < -EPS]
    grow = at[at["binding_constraint"] == "grow"]
    own = grow[grow["credibility_level"] == "segment"]

    n = len(grow)
    out.append(("Grow happens in this run (the rules below are tested on real decreases)",
                n > 0 or not require_grow,
                f"{n} rows, {grow['segment_id'].nunique()} segments, books {sorted(grow['BOOK'].unique())}"))
    if not s["allow"]:
        add("allow_decreases off: no price below 0", dec, len(at))
        return out
    add("Every decrease comes from the Grow rule", dec[dec["binding_constraint"] != "grow"], len(dec))
    add(f"A decrease stays inside the grid (>= its bottom {s['min']:+.0%})",
        dec[dec["optimal_premium_change"] < s["min"] - EPS], len(dec))
    add(f"Only segments well under target take one (no change <= target {s['target']:.0%} - {s['headroom']:.0%})",
        dec[dec["nochange_combined_ratio"] > s["target"] - s["headroom"] + 1e-12], len(dec))
    add("A decrease stays under target", dec[dec["combined_ratio"] > s["target"] + 1e-12], len(dec))
    add("A decrease earns more than no change (its own figures)", dec[~(dec["profit_change_own"] > 0)], len(dec))
    add("A decrease keeps the retention floor", dec[dec["pass_retention"] != True], len(dec))        # noqa: E712
    add("A decrease is a calculated, feasible scenario", dec[dec["is_feasible"] != True], len(dec))  # noqa: E712

    # The decrease with the most profit among those the rule allows (credible segments, which choose their own price)
    ok = res[(res["premium_change"] < -EPS) & (res["is_feasible"] == True)                         # noqa: E712
             & (res["combined_ratio"] <= s["target"] + 1e-12) & (res["profit_change"] > 0)
             & (res["nochange_combined_ratio"] <= s["target"] - s["headroom"] + 1e-12)]
    best = ok.groupby(KEY)["underwriting_profit"].max().rename("BEST")
    chk = own.join(best, on=KEY)
    add("A credible segment takes the most profitable allowed decrease",
        chk[(chk["BEST"] - chk["underwriting_profit"]).abs() > 1.0], len(chk))
    # A credible segment with an allowed decrease that holds anyway would mean the rule was skipped
    held = opt[(opt["credibility_level"] == "segment") & (opt["optimal_premium_change"].abs() < EPS)
               & (opt["binding_constraint"] == "under target")].join(best, on=KEY)
    add("No credible segment holds when an allowed decrease exists", held[held["BEST"].notna()], len(held))
    borrowed = dec[dec["credibility_level"] != "segment"]
    add("A small segment takes its group's decrease only if it earns it itself",
        borrowed[~(borrowed["profit_change_own"] > 0) | (borrowed["combined_ratio"] > s["target"] + 1e-12)], len(borrowed))
    add("The portfolio floor never creates a decrease",
        at[(at["binding_constraint"] == "portfolio retention floor") & (at["optimal_premium_change"] < -EPS)], len(at))

    if verdict is not None:
        per_book = {b: int(k) for b, k in grow.groupby("BOOK")["segment_id"].nunique().items()}
        v = verdict.set_index("BOOK")
        bad = [b for b, k in per_book.items() if b not in v.index or v.at[b, "verdict"] != "worth it now"
               or int(v.at[b, "segments_grow_now"]) != int(k)]
        out.append(("Decrease check says 'worth it now' with the same count in every book that grows", not bad,
                    f"books growing: {dict(per_book)}; mismatched: {bad or 'none'}"))
    return out


def compare_runs(on: Path, off: Path) -> list[tuple[str, bool, str]]:
    """Grow on against Grow off, same price reaction: only the Grow segments, and increases the portfolio floor had to
    hold back (Grow keeps more customers, so the floor binds less), may differ."""
    a = pd.read_csv(on / "fact_optimal_scenarios.csv").set_index(KEY)
    b = pd.read_csv(off / "fact_optimal_scenarios.csv").set_index(KEY)
    j = a[["optimal_premium_change", "binding_constraint", "expected_profit"]].join(
        b[["optimal_premium_change", "binding_constraint", "expected_profit"]], rsuffix="_off", how="outer")
    moved = j[(j["optimal_premium_change"] - j["optimal_premium_change_off"]).abs() > EPS]
    grow = moved["binding_constraint"] == "grow"
    floor = (moved["binding_constraint"] == "portfolio retention floor") | (moved["binding_constraint_off"] == "portfolio retention floor")
    other = moved[~grow & ~floor]
    g = j[j["binding_constraint"] == "grow"]
    gain = float((g["expected_profit"] - g["expected_profit_off"]).sum())
    return [
        ("Same rows priced with Grow on and off", len(a) == len(b) and j.notna().all(axis=None), f"{len(a)} vs {len(b)}"),
        ("Grow moves no other segment's price (portfolio-floor knock-on excepted)", other.empty,
         f"{len(moved)} rows moved: {int(grow.sum())} Grow, {int((~grow & floor).sum())} portfolio floor, {len(other)} other"),
        ("Grow segments earn more than with Grow off", bool(len(g)) and bool((g["expected_profit"] > g["expected_profit_off"]).all()),
         f"profit gained on {len(g)} rows: {gain:,.0f}"),
    ]


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
    from settings import load_config
    rows = run_checks(Path(sys.argv[1]), load_config(), require_grow=False)
    for name, ok, detail in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")
    sys.exit(0 if all(ok for _, ok, _ in rows) else 1)
