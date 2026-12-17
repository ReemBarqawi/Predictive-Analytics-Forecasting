"""
switch_basis.py — after INCLUDE_COMMISSION / INCLUDE_GENERAL_EXPENSES change in DSSCDE.DSS_CONFIG: points the
report at the matching result basis in seconds, with no pipeline run (pipeline/bases.py). Then refresh Power BI.

    python switch_basis.py                 # read the flags from Oracle, then switch
    python switch_basis.py --no-extract    # use the last extract in data/raw/ (no Oracle connection)

Both flags 0 = loss basis (Loss Ratio); both 1 = combined basis (Combined Ratio). Mixed flags stop it.
A new GENERAL_EXPENSE_RATE is a new number, not a switch: it needs a normal run (run_all.py).
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PIPELINE = ROOT / "pipeline"


def main():
    ap = argparse.ArgumentParser(description="Point the report at the basis the DSS_CONFIG flags choose")
    ap.add_argument("--no-extract", action="store_true", help="use the last dss_config extract in data/raw/")
    args = ap.parse_args()
    os.environ["AMAN_SOURCE"] = "oracle"
    os.environ.pop("AMAN_BASIS", None)
    if not args.no_extract:
        r = subprocess.run([sys.executable, str(PIPELINE / "00_extract_oracle.py"), "--only", "dss_config"], cwd=ROOT)
        if r.returncode != 0:
            sys.exit("Could not read DSS_CONFIG from Oracle (see above). Nothing was switched.")
    sys.path.insert(0, str(PIPELINE))
    import bases
    basis = bases.chosen_basis()
    before = (bases.live_root() / "ACTIVE_BASIS.txt")
    was = before.read_text(encoding="utf-8").strip() if before.exists() else "unknown"
    n = bases.publish(basis)
    label = "Loss Ratio" if basis == "loss" else "Combined Ratio"
    print(f"Report basis: {was} -> {basis} ({label}); {n} files linked.")
    print("Now refresh Power BI (Desktop: Refresh; Report Server: the model's scheduled refresh or Refresh now).")


if __name__ == "__main__":
    main()
