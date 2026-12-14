"""
P1-9 backtest gate for "Grow" (price decreases), on the Oracle results.

On Oracle, Grow changes no price at the company's price reaction, so the gate has nothing to compare. This test makes
customers price-sensitive (the "high" case's k, default 80) so that Grow does move prices, then:

  1. reruns step 09 (optimizer) and step 13 (the reconcile gate) with Grow on: the gate must pass;
  2. checks every decrease against the Grow rules (tests/grow_checks.py);
  3. reruns step 09 with Grow off at the same price reaction: no decreases, and only Grow segments change.

Nothing touches the real results: it works in a scratch folder (default data/trial_grow) holding a copy of
data/real's small files; the four large input files that steps 09 and 13 only read are hard links, checked unchanged at
the end. Steps after 09 that 13 does not read (10, 27 with its database sync, 12, 15, 26, 19) are not run.

    .venv/Scripts/python.exe tests/grow_backtest.py               # about 3 minutes
    .venv/Scripts/python.exe tests/grow_backtest.py --k-high 40   # another price reaction (% of renewers lost at +10%)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "pipeline"))
import grow_checks  # noqa: E402
from settings import _merge  # noqa: E402

REAL = ROOT / "data" / "real"
LINKED = {"fact_policy.csv", "fact_policy_pricing.csv", "fact_claim.csv", "fact_vehicle.parquet"}   # read only by 09/13
WRITES = {"fact_optimizer_books.csv", "fact_scenario_results.csv", "fact_optimal_scenarios.csv", "fact_optimizer_run.csv",
          "fact_floor_sensitivity.csv", "fact_decrease_check.csv", "fact_decrease_verdict.csv",
          "fact_forecast_alignment.csv", "fact_renewal_alignment.csv", "fact_reconciliation.csv"}


def toml_dump(d: dict, prefix: str = "") -> str:
    """Enough TOML for a config: tables, strings, numbers, booleans, lists of those."""
    def val(v):
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, (int, float)):
            return repr(v)
        if isinstance(v, str):
            return json.dumps(v)
        if isinstance(v, list):
            return "[" + ", ".join(val(x) for x in v) + "]"
        if isinstance(v, dict):
            return "{" + ", ".join(f"{json.dumps(k)} = {val(x)}" for k, x in v.items()) + "}"
        raise TypeError(type(v))
    flat = [f"{k} = {val(v)}" for k, v in d.items() if not isinstance(v, dict) or not v]
    lines = ([f"[{prefix}]"] if prefix and flat else []) + flat
    for k, v in d.items():
        if isinstance(v, dict) and v:
            lines += ["", toml_dump(v, f"{prefix}.{k}" if prefix else k)]
    return "\n".join(lines)


def prepare(work: Path) -> dict[str, tuple[int, int]]:
    """Scratch output root: small files copied, large read-only inputs hard-linked. Returns the linked files' state."""
    if work.exists():
        shutil.rmtree(work)
    (work / "02_facts").mkdir(parents=True)
    for f in (REAL / "02_facts").iterdir():
        if f.is_file():
            dst = work / "02_facts" / f.name
            if f.name in LINKED:
                os.link(f, dst)
            else:
                shutil.copy2(f, dst)
    shutil.copytree(REAL / "03_dims", work / "03_dims")
    shutil.copytree(REAL / "models", work / "models")
    (work / "reports").mkdir()
    assert not (LINKED & WRITES)
    return {n: ((REAL / "02_facts" / n).stat().st_size, (REAL / "02_facts" / n).stat().st_mtime_ns) for n in LINKED}


def config_for(work: Path, k_high: float, allow: bool) -> tuple[Path, dict]:
    """The machine's config.local.toml with the scratch folders and the test's settings on top."""
    local = ROOT / "config.local.toml"
    base = tomllib.loads(local.read_text(encoding="utf-8")) if local.exists() else {}
    over = {"profiles": {"oracle": {"output_root": work.as_posix(), "models_dir": (work / "models").as_posix(),
                                    "reports_dir": (work / "reports").as_posix()}},
            "pricing": {"allow_decreases": allow},
            "optimizer": {"sensitivity_cases": {"high": float(k_high)}}}
    cfg_local = _merge(base, over)
    path = work / f"config.grow_{'on' if allow else 'off'}.toml"
    path.write_text(toml_dump(cfg_local) + "\n", encoding="utf-8")
    full = _merge(tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8")), cfg_local)
    tomllib.loads(path.read_text(encoding="utf-8"))   # the file must read back
    return path, full


def step(script: str, cfg_path: Path, log) -> bool:
    env = {**os.environ, "AMAN_SOURCE": "oracle", "AMAN_LOCAL_CONFIG": str(cfg_path), "PYTHONIOENCODING": "utf-8"}
    t0 = time.time()
    r = subprocess.run([sys.executable, str(ROOT / "pipeline" / script)], cwd=ROOT, env=env,
                       stdout=log, stderr=subprocess.STDOUT)
    log.write(f"--- {script} exit {r.returncode} in {time.time() - t0:.0f}s\n")
    log.flush()
    print(f"  {script}: exit {r.returncode} in {time.time() - t0:.0f}s")
    return r.returncode == 0


def gate_summary(facts: Path) -> str:
    import pandas as pd
    t = pd.read_csv(facts / "fact_reconciliation.csv")
    return f"{(t['STATUS'] != 'FAIL').sum()} of {len(t)} checks pass"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k-high", type=float, default=50.0,
                    help="price reaction of the 'high' case, %% of renewers lost at +10%% (default 50; 2026-12-14 was slope 80)")
    ap.add_argument("--work", type=Path, default=ROOT / "data" / "trial_grow")
    a = ap.parse_args()
    work = a.work.resolve()
    print(f"Grow backtest: 'high' case k = {a.k_high:g}, scratch folder {work}")
    linked = prepare(work)
    rows: list[tuple[str, bool, str]] = []
    with open(work / "run.log", "w", encoding="utf-8") as log:
        cfg_on, full_on = config_for(work, a.k_high, allow=True)
        ok09 = step("09_profit_optimizer.py", cfg_on, log)
        ok13 = ok09 and step("13_reconcile.py", cfg_on, log)
        rows.append(("Step 09 runs with Grow on", ok09, ""))
        rows.append(("Reconcile gate (step 13) passes with Grow on", ok13,
                     gate_summary(work / "02_facts") if (work / "02_facts" / "fact_reconciliation.csv").exists() else "no result"))
        if ok09:
            rows += grow_checks.run_checks(work / "02_facts", full_on, require_grow=True)
            keep = work / "grow_on"
            keep.mkdir()
            for n in WRITES:
                if (work / "02_facts" / n).exists():
                    shutil.copy2(work / "02_facts" / n, keep / n)
            cfg_off, full_off = config_for(work, a.k_high, allow=False)
            ok_off = step("09_profit_optimizer.py", cfg_off, log)
            rows.append(("Step 09 runs with Grow off (control)", ok_off, ""))
            if ok_off:
                rows += [(f"Control: {n}", o, d) for n, o, d in
                         grow_checks.run_checks(work / "02_facts", full_off, require_grow=False)[1:]]
                rows += grow_checks.compare_runs(keep, work / "02_facts")
    after = {n: ((REAL / "02_facts" / n).stat().st_size, (REAL / "02_facts" / n).stat().st_mtime_ns) for n in LINKED}
    rows.append(("Real results untouched (linked inputs unchanged)", after == linked, ", ".join(sorted(LINKED))))

    passed = sum(ok for _, ok, _ in rows)
    report = [f"# Grow (P1-9) backtest, {date.today()}", "",
              f"Oracle results in `data/real`, rerun in `{work.relative_to(ROOT).as_posix() if work.is_relative_to(ROOT) else work}` "
              f"with the 'high' price reaction k = {a.k_high:g} (config: {a.k_high:g}; real: "
              f"{tomllib.loads((ROOT / 'config.toml').read_text(encoding='utf-8'))['optimizer']['sensitivity_cases']['high']:g}). "
              "Steps 09 and 13 with Grow on, step 09 again with Grow off.", "",
              f"**{passed} of {len(rows)} checks pass.**", "", "| Result | Check | Detail |", "|---|---|---|"]
    report += [f"| {'PASS' if ok else '**FAIL**'} | {n} | {d.replace('|', '/')} |" for n, ok, d in rows]
    out = work / "grow_backtest.md"
    out.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(f"{'PASS' if ok else 'FAIL'}  {n}: {d}" for n, ok, d in rows))
    print(f"\n{passed} of {len(rows)} checks pass; report {out}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
