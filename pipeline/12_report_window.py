"""
12_report_window.py — the policy years the dashboard shows.

The models use the full history. Power BI loads only the latest [report] years policy years
(config.toml), ending at the current year, plus the forecast months. This step works out those
years from the data and writes them for Power BI to filter on.

Current year = the last calendar year the claims reach to its end (claims to 18 Jan 2025 -> 2024).
Forecast year = the year after it. Its months that the data already covers in full are actuals,
the rest come from the forecast (claims to 18 Jan 2025 -> 2025, 0 actual months; claims to
30 Jun 2025 -> still 2025, 5 actual months). When the claims reach 31 Dec 2025 both roll on a year.
Every page reads these two years from here, so they cannot drift apart.
History years = every policy year the pipeline's all-years tables cover, up to the year of the
data cut-off (policy years after it are data errors).

The two large tables are also written as report copies holding only those years, so Power BI's
refresh reads a small file instead of the full one. The policy copy keeps only the columns the
report uses (it only counts policies per segment); the claim copy keeps every column.

Reads : 02_facts/fact_claim.csv, 02_facts/fact_segment_performance_by_year.csv,
        02_facts/fact_policy_pricing.csv
Writes: 03_dims/dim_report_window.csv   one row:
        DATA_CUTOFF, CURRENT_YEAR, FIRST_YEAR, REPORT_YEARS, HISTORY_FIRST_YEAR, HISTORY_LAST_YEAR,
        FORECAST_YEAR, FORECAST_ACTUAL_MONTHS
        02_facts/fact_policy_pricing_report.csv, 02_facts/fact_claim_report.csv
"""
import sys

import pandas as pd

import recoveries
from zone_mapping import UNSPECIFIED, report_uses_unspecified, with_line_offices, with_unspecified
from settings import S, current_year, year_basis, expected_claims_basis, report_as_of, months_known, premium_after_commission, include_admin
import credibility as cred

# Columns of fact_policy_pricing the dashboard uses: the segment keys of its relationships,
# the year and the cancelled flag (measure "BM Total Policies").
POLICY_REPORT_COLUMNS = ["POLICY_YEAR", "ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "IS_CANCELLED"]

years = int(S.config.get("report", {}).get("years", 5))
if years < 1:
    sys.exit("[report] years in config.toml must be 1 or more.")

cutoff, current = current_year()
trend_path = S.facts_dir / "fact_trend_factor.csv"

seg = pd.read_csv(S.facts_dir / "fact_segment_performance_by_year.csv", usecols=["POLICY_YEAR"])
history = seg["POLICY_YEAR"][seg["POLICY_YEAR"] <= cutoff.year]
history_first, history_last = int(history.min()), int(history.max())
first = max(current - years + 1, history_first)

later = sorted(int(y) for y in seg["POLICY_YEAR"][seg["POLICY_YEAR"] > cutoff.year].unique())
if later:
    print(f"  WARNING: policy years after the data cut-off {later}: check the extract")

forecast = current + 1
# months of the forecast year the data covers in full (the cut-off month counts only at its last day)
full_month = cutoff.month if cutoff.is_month_end else cutoff.month - 1
forecast_actual_months = full_month if cutoff.year == forecast else 0

out = pd.DataFrame([{
    "DATA_CUTOFF": cutoff.date().isoformat(),
    "CURRENT_YEAR": current,
    "FIRST_YEAR": first,
    "REPORT_YEARS": current - first + 1,
    "HISTORY_FIRST_YEAR": history_first,
    "HISTORY_LAST_YEAR": history_last,
    "FORECAST_YEAR": forecast,
    "FORECAST_ACTUAL_MONTHS": forecast_actual_months,
    "YEAR_BASIS": year_basis(),
    "YEAR_BASIS_STATUS": S.config.get("report", {}).get("year_basis_status", ""),
    "METHOD_REVIEW_STATUS": S.config.get("report", {}).get("method_review_status", ""),
    "EXPECTED_CLAIMS": expected_claims_basis(),
    "TREND_FACTOR": float(pd.read_csv(trend_path)["TREND_FACTOR"].iloc[0]) if trend_path.exists() else 1.0,
    # Settings the report's measures read, so no threshold is typed in DAX
    "TARGET_COMBINED_RATIO": S.config["business"]["target_combined_ratio"],
    # 2026-12-15: credibility is measured from the data (pipeline/credibility.py); the report reads each book's K from
    # fact_alert_basis[CRED_K]. Two levels: High / Low at 0.5, so both bands hold the same value (no Medium).
    # FULL_STANDARD_CLAIMS stays empty (the classical 1,082 standard is gone; the column is kept for the model).
    "FULL_STANDARD_CLAIMS": None,
    "RELIABILITY_HIGH": cred.HIGH,
    "RELIABILITY_LOW": cred.HIGH,
    "REPRICE_CAP": S.config["levers"]["reprice_cap"],
    "UW_SEVERITY_REDUCTION": S.config["levers"]["uw_severity_reduction"],
    "GLIDE_UW_SHARE_MONTH_9": S.config["levers"]["glide_uw_share_month_9"],
    "ANNUAL_GROWTH_DEFAULT": S.config["forecast"]["annual_growth_default"],
    **{key.upper(): value for key, value in S.config["report_tiers"].items()},
    # P1-12 (added last): the date the report describes and the complete months of the current year it holds;
    # MONTHS_KNOWN < 12 = a part year (actual so far + forecast for the rest: fact_year_outlook.csv)
    "AS_OF_DATE": report_as_of().date().isoformat(),
    "MONTHS_KNOWN": months_known(),
    # P1-25 (added last): the commission and admin settings this run used, so every measure and text follows them
    "PREMIUM_BASIS": "after_commission" if premium_after_commission() else "before_commission",
    "INCLUDE_ADMIN": include_admin(),
    "CLAIMS_BASIS": recoveries.basis(),      # P1-11: "net_of_recovery" (the manager's formula) or "gross"
}])
path = S.dims_dir / "dim_report_window.csv"
out.to_csv(path, index=False, encoding="utf-8")
print(f"  claims to {cutoff.date()}: current year {current}; dashboard shows {first}-{current} "
      f"(history {history_first}-{history_last}); forecast year {forecast} "
      f"({forecast_actual_months} months actual)")
print(f"Wrote {path}")


def in_window(df: pd.DataFrame) -> pd.DataFrame:
    return df[pd.to_numeric(df["POLICY_YEAR"], errors="coerce").between(first, current)]


# Read as text so every value is written back exactly as the earlier steps wrote it.
text = dict(dtype=str, keep_default_na=False)
policies = pd.concat(in_window(chunk) for chunk in pd.read_csv(
    S.facts_dir / "fact_policy_pricing.csv", usecols=POLICY_REPORT_COLUMNS, chunksize=500_000, **text))
claims_all = pd.read_csv(S.facts_dir / "fact_claim.csv", **text)
claims_report = in_window(claims_all)
if year_basis() == "written_year":
    # The claim-detail cards sit beside the current-year levers: same policies.
    policies = policies[policies["POLICY_YEAR"] == str(current)]
    claims_report = claims_report[claims_report["POLICY_YEAR"] == str(current)]
# UW Controls' "high-cost" claim, carried on every claim row so each line is judged on its own size (plan F6)
motor_limit = float(S.config["report_tiers"]["high_severity_claim"])
claims_report = claims_report.assign(HIGH_SEVERITY_LIMIT=motor_limit)
for name, df in (("fact_policy_pricing_report", policies[POLICY_REPORT_COLUMNS]),
                 ("fact_claim_report", claims_report)):
    out_path = S.facts_dir / f"{name}.csv"
    df.to_csv(out_path, index=False, encoding="utf-8")
    print(f"Wrote {len(df):,} rows, {out_path.stat().st_size / 1e6:,.0f} MB -> {out_path}")


def lines_detail() -> None:
    """Plan F6: the other lines' claim and policy detail in motor's report layout (Paid Claims, Bonus-Malus, UW
    Controls), each class at its own year (the current one, or its latest usable year at most one before, as the
    report's Today Year). Their policy keys are text, so each policy gets a number of its own above
    LINES_POLICY_KEY_BASE (never a motor number). Each department's high-cost claim: [lines] high_severity_claim,
    else the size above which the same share of its claims lies as motor's claims above motor's limit."""
    import importlib
    import numpy as np
    files = [S.facts_dir / "fact_line_claim_report.csv", S.facts_dir / "fact_line_policy_report.csv"]
    if not (S.facts_dir / "fact_line_policy.parquet").exists():
        for f in files:
            f.unlink(missing_ok=True)
        return
    kp, kc = importlib.import_module("21_lines_pricing").kept()
    kp = kp[kp["POLICY_YEAR"].between(current - 1, current)]
    year = kp[kp["TOTAL_PREMIUM"] != 0].groupby("CLASS_DESC")["POLICY_YEAR"].max().rename("TODAY_YEAR")
    kp = kp.join(year, on="CLASS_DESC")
    kp = kp[kp["POLICY_YEAR"] == kp["TODAY_YEAR"]]
    pol = kp.assign(IS_CANCELLED=kp["TOTAL_PREMIUM"] <= 0)[POLICY_REPORT_COLUMNS]
    c = kc.join(year, on="CLASS_DESC")
    c = c[c["POLICY_YEAR"] == c["TODAY_YEAR"]]
    # a claim's office is that of the policy step 20 matched it to (either matching rule); one that matched none
    # is filed under the "Unspecified" office (plan 6a), as kept() files it under the "Unspecified" zone
    office = kp.drop_duplicates(["POLICY_NO", "POLICY_YEAR"]).set_index(["POLICY_NO", "POLICY_YEAR"])["OFFICE_NAME"]
    c = c.join(office, on=["MATCHED_POLICY_NO", "POLICY_YEAR"])
    c["OFFICE_NAME"] = c["OFFICE_NAME"].fillna(UNSPECIFIED)
    key = pd.factorize(c["POLICY_NO"].astype(str) + "|" + c["POLICY_YEAR"].astype(str))[0]
    motor_share = float((pd.to_numeric(claims_report["ULTIMATE_CLAIM"], errors="coerce") > motor_limit).mean())
    hist = kc[kc["POLICY_YEAR"] >= current - 4]
    set_limits = S.config.get("lines", {}).get("high_severity_claim", {})
    limit = {d: float(set_limits[d]) if d in set_limits else float(g["INCURRED"].quantile(1 - motor_share))
             for d, g in hist.groupby("DEPARTMENT")}
    out = pd.DataFrame({
        "DEPARTMENT_NAME": c["DEPARTMENT"], "COB": c["CLASS_NO"], "COB_DESC": c["CLASS_DESC"],
        "POLICY_TYPE_DESC": c["POLICY_TYPE_DESC"], "OFFICE_NAME": c["OFFICE_NAME"],
        "POLICY_NO": LINES_POLICY_KEY_BASE + key, "POLICY_YEAR": c["POLICY_YEAR"], "CLM_NO": c["CLM_NO"],
        "CLM_YEAR": c["CLM_YEAR"], "ACC_TYPE_DESC": c["ACC_TYPE_DESC"], "ACC_DATE": c["ACC_DATE"].dt.date,
        "CLOSE_DATE": c["CLOSE_DATE"], "TOTAL_EST": c["TOTAL_EST"], "TOTAL_PAID": c["TOTAL_PAID"],
        "RECOVERY_AMT": c["RECOVERY_AMT"], "POLICY_MATCHED": c["MATCH"].ne("unmatched"),
        "ULTIMATE_CLAIM": c["INCURRED"], "INCURRED": c["INCURRED"],
        "CASE_RESERVE": (c["TOTAL_EST"] - c["TOTAL_PAID"]).clip(lower=0),
        "HIGH_SEVERITY_LIMIT": c["DEPARTMENT"].map(limit)})
    out.to_csv(files[0], index=False, encoding="utf-8")
    pol.to_csv(files[1], index=False, encoding="utf-8")
    print(f"Other lines: {len(pol):,} policies and {len(out):,} claims at each class's year "
          f"({', '.join(f'{k} {v}' for k, v in year.items())}); high-cost claim: "
          + ", ".join(f"{d} {v:,.0f}" + ("" if d in set_limits else f" (same {motor_share:.1%} of claims as motor)")
                      for d, v in limit.items()))


LINES_POLICY_KEY_BASE = 9_000_000_000_000_000
lines_detail()


def settle_unspecified_zone() -> None:
    """Plan 6a: dim_zone holds the other lines' own offices too, and lists the "Unspecified" office and zone only when a file the report links to a zone uses it,
    so the zone slicers never offer an empty "Unspecified" nor show (Blank). Run here, after every step that writes
    those files (step 15 only adds alerts on the zones already in them)."""
    path = S.dims_dir / "dim_zone.csv"
    dim = pd.read_csv(path, dtype=str, keep_default_na=False)
    used = report_uses_unspecified(S.facts_dir)
    with_unspecified(with_line_offices(dim, S.raw_dir), used).to_csv(path, index=False, encoding="utf-8")
    print(f"dim_zone: \"{UNSPECIFIED}\" " + ("listed (a report row uses it)" if used else "not listed (no report row uses it)"))


settle_unspecified_zone()
