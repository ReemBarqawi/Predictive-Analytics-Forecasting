"""
run_all.py — runs the Aman Prediction pipeline end to end, in dependency order.

    python run_all.py                          # source from config.toml ([run] source)
    python run_all.py --source synthetic       # demo data (Excel files in ORIGINAL_DATA/)
    python run_all.py --source oracle          # company warehouse: extract, prepare, models
    python run_all.py --source oracle --skip-extract   # reuse the last extract in data/raw/
    python run_all.py --from 5                 # every step numbered 5 or more, in run order (earlier outputs must exist)
    python run_all.py --only 9 10              # run just these steps
    python run_all.py --source oracle --check-connection   # test the warehouse login only
    python run_all.py --only 18 16             # reload the paginated report's table, (re)send the alerts email
    python run_all.py --scheduled              # Task Scheduler, hourly: the alerts and their email, when due

--scheduled builds the alerts from the files the report already reads (no warehouse extract) and emails
them, when the settings table asks for it (run_now, or the schedule) or when those files changed since the
last run. When and to whom are in the settings tables (pipeline/settings_db.py), not in files.

A full run ends with step 18 (results into SQL Server for the paginated report) and step 16 (the alerts
email), but only when the reconcile gate (13) passed.

Results go to the output folder of the chosen source (config.toml [profiles]); point Power BI's
DataFolder parameter at it. Every run is recorded in data/run_log.csv.

Oracle runs build two result bases (pipeline/bases.py): loss (premium after commission, no general expenses) and
combined (full premium, commission + general expenses as costs), each in <output_root>/bases/<basis>/. The live
folder links to the one the DSS_CONFIG flags choose. After a flag change run switch_basis.py and refresh; no
pipeline run. Steps 0, 23, 4 and 2 run once (their results are the same on both bases); the rest run twice.
"""
import argparse
import csv
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PIPELINE = ROOT / "pipeline"
RUN_LOG = ROOT / "data" / "run_log.csv"

MODEL_STEPS = [
    (4, "04_backtest.py"),           # first: chooses the GLMs' training window that 2 fits on
    (2, "02_glm_refit.py"),
    (3, "03_pure_premium.py"),
    (14, "14_reserving.py"),         # claims to ultimate: steps 5, 7 and 9 read it
    (17, "17_renewal.py"),           # renewal rate per segment (vehicle link): step 9 reads it
    (11, "11_build_alerts.py"),
    (5, "05_segment_performance_by_year.py"),
    (7, "07_forecast_seasonal.py"),
    (8, "08_forecast_kpi_cards.py"),
    # other lines, before the optimizer: step 9 prices their pricing book (step 24) with motor's
    (20, "20_lines_quality.py"),     # other lines: quality rules (skips itself without their extract)
    (21, "21_lines_pricing.py"),     # other lines: credibility loss-ratio price indication
    (22, "22_lines_forecast.py"),    # other lines: forecast per class for the Forecast page
    (24, "24_lines_pricing_book.py"),  # other lines: pricing book (motor's contract) for step 9
    (25, "25_lines_alerts.py"),      # other lines: alert inputs in motor's layout (step 15, Management Alerts)
    (6, "06_lever_allocation.py"),   # levers for every line (reads step 21's segment results)
    (9, "09_profit_optimizer.py"),   # every book: motor and each other-lines department, each on its own
    (10, "10_underwriting_pnl.py"),
    (27, "27_scenarios.py"),         # What-If scenarios (presets + saved) for the Scenario slicer; checks them on step 9's grid
    (28, "28_path_to_profit.py"),    # Path to Profitability (P2): the company's actions, checked, with their phase
    (12, "12_report_window.py"),
    (15, "15_official_alerts.py"),   # the alerts at the approved target: needs steps 5, 9, 11 and 12
    (26, "26_claim_patterns.py"),    # report only: calendar patterns in motor claims
    (19, "19_data_breaks.py"),       # report only: changes in the data and the training windows chosen
]
GATE = (13, "13_reconcile.py")      # always closes a run: a failure means do not refresh the report
# Only after the gate passed, on a full run or when asked for: load the results for the paginated
# report, then email the alerts (which may render that report).
EMAIL = (16, "16_email_alerts.py")
AFTER_GATE = [(18, "18_load_results_db.py"), EMAIL]
# --scheduled: the alerts only, from the files the report reads (no warehouse extract, no models)
ALERT_STEPS = [(15, "15_official_alerts.py"), GATE] + AFTER_GATE
ALERT_INPUTS = ["fact_alert_basis.csv", "fact_segment_performance_by_year.csv", "fact_optimal_scenarios.csv"]
STEPS = {
    "synthetic": [(1, "01_build_synthetic_data.py")] + MODEL_STEPS,
    # 23 checks the extract against the data contract before anything is built from it (stops a bad extract)
    "oracle": [(0, "00_extract_oracle.py"), (23, "23_validate_extract.py"), (1, "01_prepare_real.py")] + MODEL_STEPS,
}
KEY_TABLES = ["fact_policy", "fact_claim", "fact_earned_premium", "fact_segment_performance",
              "fact_optimal_scenarios", "fact_alerts", "fact_alerts_official"]


def git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "pipeline", "config.toml"],
                               cwd=ROOT, capture_output=True, text=True).stdout.strip()
        return out + ("+changes" if dirty else "")
    except Exception:
        return "unknown"


def row_count(path: Path) -> int | str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return sum(1 for _ in f) - 1
    except FileNotFoundError:
        return ""


def write_run_log(source: str, steps: list, status: str, seconds: float) -> None:
    os.environ["AMAN_SOURCE"] = source
    sys.path.insert(0, str(PIPELINE))
    from settings import get_settings   # after AMAN_SOURCE is set
    s = get_settings()
    row = {"run_at": datetime.now().isoformat(timespec="seconds"), "source": source,
           "status": status, "steps": " ".join(str(n) for n, _ in steps),
           "seconds": round(seconds), "git": git_commit(), "output_root": str(s.output_root)}
    row.update({t: row_count(s.facts_dir / f"{t}.csv") for t in KEY_TABLES})
    RUN_LOG.parent.mkdir(parents=True, exist_ok=True)
    old_fields, rows = [], []
    if RUN_LOG.exists():
        with open(RUN_LOG, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            old_fields, rows = reader.fieldnames or [], list(reader)
    if old_fields == list(row):
        with open(RUN_LOG, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=old_fields).writerow(row)
    else:
        # New file, or a table was added to KEY_TABLES: rewrite with the wider header.
        fields = list(row) + [c for c in old_fields if c not in row]
        with open(RUN_LOG, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, restval="", extrasaction="ignore")
            w.writeheader()
            w.writerows(rows + [row])
    print(f"Run recorded in {RUN_LOG}")


def run_steps(steps: list, out=None, extra: dict | None = None, basis: str | None = None,
              windows: list | None = None) -> str:
    """Runs the steps in order; stops at the first failure. Returns "ok" or "failed at step N".
    extra: {step number: [arguments]} passed to that step. basis: run them on that result basis (AMAN_BASIS,
    pipeline/bases.py); None = the live folder. windows: gets (start, end) of each shared step that ran."""
    import bases
    env = {k: v for k, v in os.environ.items() if k != "AMAN_BASIS"}
    if basis:
        env["AMAN_BASIS"] = basis
    tag = f" [{basis}]" if basis else ""
    for num, script in steps:
        print(f"\n{'=' * 70}\n[{num:>2}] {script}{tag}\n{'=' * 70}", flush=True)
        t0 = time.time()
        result = subprocess.run([sys.executable, str(PIPELINE / script)] + (extra or {}).get(num, []), cwd=ROOT,
                                stdout=out, stderr=subprocess.STDOUT if out else None, env=env)
        if result.returncode != 0:
            print(f"\nFAILED at step {num}{tag}: {script} (exit code {result.returncode})", flush=True)
            return f"failed at step {num}{tag}"
        if windows is not None and num in bases.SHARED_STEPS:
            windows.append((t0, time.time()))
        print(f"--- step {num}{tag} done in {time.time() - t0:.0f}s", flush=True)
    return "ok"


def run_two_bases(steps: list, all_steps: list) -> str:
    """Oracle runs (user 2026-12-16): builds the loss and the combined basis, each in its own folder, then links
    the basis the DSS_CONFIG flags choose into the live folder Power BI reads. Flipping the flags later needs
    only switch_basis.py and a refresh. Shared steps (bases.SHARED_STEPS) run once, on the chosen basis."""
    import bases
    first = [s for s in steps if s[0] in (0, 23)]          # the extract and its check: before the flags are read
    status = run_steps(first)
    if status != "ok":
        return status
    chosen = bases.chosen_basis()                           # after step 0: the flags just extracted
    other = next(b for b in bases.BASES if b != chosen)
    chain = [s for s in steps if s not in first]
    print(f"\nBases: {chosen} (the flags' choice, built first and shown in the report), then {other}", flush=True)

    if bases.bootstrap(chosen):
        print(f"  {chosen}: new folder, started from the live results", flush=True)
    bases.clear_ready(chosen)
    windows = []
    status = run_steps(chain, basis=chosen, windows=windows)
    if status != "ok":
        return status
    bases.mark_ready(chosen)
    print(f"\nLive folder -> {chosen}: {bases.publish(chosen)} files linked", flush=True)

    if not bases.has_results(other):
        # first run: the other basis starts as a copy and runs every step that differs between the bases
        bases.copy_all(chosen, other)
        rest = [s for s in all_steps if s[0] not in bases.SHARED_STEPS and s not in AFTER_GATE]
        print(f"\n{other}: new folder, copied from {chosen}; runs every step that differs", flush=True)
    else:
        n = bases.mirror(chosen, other, windows)
        rest = [s for s in chain if s[0] not in bases.SHARED_STEPS]
        print(f"\n{other}: {n} files from the shared steps copied over", flush=True)
    if GATE not in rest:
        rest.append(GATE)
    bases.clear_ready(other)
    status = run_steps(rest, basis=other)
    if status == "ok":
        bases.mark_ready(other)
    return status


def last_due(s: dict, now: datetime) -> datetime | None:
    """The latest scheduled moment at or before now (settings_db: schedule_*); None when manual."""
    freq = s["schedule_frequency"].strip().lower()
    if freq not in ("daily", "weekly", "monthly"):
        return None
    hh, mm = (int(x) for x in s["schedule_time"].split(":"))
    at = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if freq == "daily":
        return at if at <= now else at - timedelta(days=1)
    if freq == "weekly":
        day = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"].index(s["schedule_weekday"].strip().lower()[:3])
        at -= timedelta(days=(at.weekday() - day) % 7)
        return at if at <= now else at - timedelta(days=7)
    day = min(max(int(s["schedule_monthday"]), 1), 28)   # 1-28: every month has the day
    at = at.replace(day=day)
    if at > now:
        at = (at.replace(day=1) - timedelta(days=1)).replace(day=day)
    return at


def scheduled_run(source: str) -> int:
    """Hourly from Task Scheduler. Builds and emails the alerts from the files the report reads (no
    warehouse extract), when one of these holds: the manager set run_now, the schedule time has passed
    since the last run, or the alert data files changed since the last run. Output goes to
    data/scheduled_runs.log; each run is recorded in the RunLog table."""
    import settings_db
    from settings import S
    if not settings_db.configured():
        print("--scheduled needs [results_db] in config.local.toml (the settings tables)")
        return 1
    now = datetime.now()
    with settings_db.connect() as conn:
        s = settings_db.get_settings(conn)
        last, last_status = settings_db.last_run(conn)
    data_files = [S.facts_dir / f for f in ALERT_INPUTS]
    changed = max((f.stat().st_mtime for f in data_files if f.exists()), default=0)
    reason = None
    if s["run_now"].strip() == "1":
        reason = "run now requested"
    elif last_status == "running" and last and (now - last) < timedelta(hours=6):
        return 0                                   # the previous run is still going
    elif last is None:
        reason = "first scheduled run"
    elif (due := last_due(s, now)) and last < due:
        reason = f"{s['schedule_frequency']} schedule ({due:%Y-%m-%d %H:%M})"
    elif datetime.fromtimestamp(changed) > last:
        reason = "the report's data files changed"
    check_log = ROOT / "data" / "scheduled_checks.log"
    with open(check_log, "a", encoding="utf-8") as f:
        f.write(f"{now:%Y-%m-%d %H:%M:%S}  {reason or 'not due'}  (python: {Path(sys.executable).name})\n")
    if reason is None:
        return 0

    os.environ["PYTHONIOENCODING"] = "utf-8"
    log_path = ROOT / "data" / "scheduled_runs.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as log:
        sys.stdout = sys.stderr = log
        print(f"\n{'#' * 70}\n{now:%Y-%m-%d %H:%M:%S}  scheduled run: {reason}", flush=True)
        steps = ALERT_STEPS
        with settings_db.connect() as conn:
            if s["run_now"].strip() == "1":
                settings_db.set_setting(conn, "run_now", "0")
            run_id = settings_db.start_run(conn, reason, " ".join(str(n) for n, _ in steps))
        t0 = time.time()
        # A run the manager asked for sends the email even if these alerts went out before (e.g. to reach
        # a recipient just added); schedule and data-change runs never send the same alerts twice.
        status = run_steps(steps, out=log, extra={EMAIL[0]: ["--force"]} if reason == "run now requested" else None)
        if status != "ok":
            subprocess.run([sys.executable, str(PIPELINE / EMAIL[1]), "--failure", status], cwd=ROOT,
                           stdout=log, stderr=subprocess.STDOUT)
        with settings_db.connect() as conn:
            settings_db.finish_run(conn, run_id, status, f"see {log_path.name}")
        print(f"\nScheduled run {status}: {time.time() - t0:.0f}s", flush=True)
        write_run_log(source, steps, status, time.time() - t0)
    return 0 if status == "ok" else 1


def main():
    parser = argparse.ArgumentParser(description="Run the Aman Prediction pipeline")
    parser.add_argument("--source", choices=sorted(STEPS), help="data source (default: config.toml)")
    parser.add_argument("--from", dest="start", type=int, default=0, help="first step to run")
    parser.add_argument("--only", type=int, nargs="+", help="run only these step numbers")
    parser.add_argument("--skip-extract", action="store_true", help="oracle: reuse data/raw/")
    parser.add_argument("--check-connection", action="store_true",
                        help="oracle: test the warehouse login and count rows, then stop")
    parser.add_argument("--scheduled", action="store_true",
                        help="Task Scheduler: if due, build and email the alerts from the report's files")
    args = parser.parse_args()

    if args.source:
        os.environ["AMAN_SOURCE"] = args.source
    sys.path.insert(0, str(PIPELINE))
    from settings import get_settings
    source = get_settings().source

    if args.scheduled:
        sys.exit(scheduled_run(source))

    if args.check_connection:
        if source != "oracle":
            sys.exit("--check-connection needs --source oracle")
        sys.exit(subprocess.run([sys.executable, str(PIPELINE / "00_extract_oracle.py"), "--check"],
                                cwd=ROOT).returncode)

    steps = [s for s in STEPS[source] if (s[0] in args.only if args.only else s[0] >= args.start)]
    if args.skip_extract:
        steps = [s for s in steps if s[0] != 0]
    steps = [s for s in steps if s not in AFTER_GATE]
    if GATE not in steps:
        steps.append(GATE)
    # The results load and the alerts email run only after a full run passed the gate, or when asked
    # for by number (--only 18 16).
    full_run = not args.only and args.start == 0
    steps += [s for s in AFTER_GATE if full_run or (args.only and s[0] in args.only)]
    print(f"Source: {source}   steps: {' '.join(str(n) for n, _ in steps)}")

    total_start = time.time()
    if source == "oracle":
        after = [s for s in steps if s in AFTER_GATE]
        status = run_two_bases([s for s in steps if s not in AFTER_GATE], STEPS[source] + [GATE])
        if status == "ok" and after:
            status = run_steps(after)                       # on the live folder (the chosen basis)
    else:
        status = run_steps(steps)
    if status != "ok" and EMAIL in steps:
        # No alerts email after a failed run; tell [email] admin_to instead (if configured).
        subprocess.run([sys.executable, str(PIPELINE / EMAIL[1]), "--failure", status], cwd=ROOT)
    seconds = time.time() - total_start
    print(f"\nPipeline {status}: {len(steps)} steps planned, {seconds:.0f}s")
    write_run_log(source, steps, status, seconds)
    sys.exit(0 if status == "ok" else 1)


if __name__ == "__main__":
    main()
