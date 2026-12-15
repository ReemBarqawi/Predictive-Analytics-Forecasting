"""
05_segment_performance_by_year.py
---------------------------------
Builds fact_segment_performance_by_year.csv at the grain
    ZONE x CLASS_DESC x POLICY_TYPE_DESC x POLICY_YEAR
so Power BI can filter by policy year instead of summing every year.

Inputs (already produced by the pipeline, nothing is regenerated):
    02_facts/fact_earned_premium.csv
    02_facts/fact_policy_pricing.csv
    02_facts/fact_claim.csv
Output:
    02_facts/fact_segment_performance_by_year.csv

Rates come from config.toml ([business], [credibility]); the safe zone follows the target (settings.safe_zone_status):
    admin expense      = admin rate x earned premium
    break-even premium = (claims x (1 + risk margin) + commission) / (1 - admin rate)
    safe zone          = Green up to the target, Yellow up to 100%, Red above
    credibility        = Full, Partial by claim count, else Low

Claims: ULTIMATE_CLAIMS comes from step 14 (fact_claims_ultimate.csv, reserving), the one place
ultimate claims are estimated, for every policy year: recorded + still to come (late reporting and
cover not yet run). Recorded claims are kept in ACTUAL_ULTIMATE_CLAIMS. Until 2026-11-10 past years
used recorded claims only and the current year whole premium x the alerts' reliable loss ratio.
"""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

# ---- settings -------------------------------------------------------------
import recoveries
from settings import S, is_motor, expected_claims_basis, last_full_year, commission_expense, admin_rate, safe_zone_status  # folders + motor classes for the active data source
FACTS = Path(sys.argv[1]) if len(sys.argv) > 1 else S.facts_dir
LATEST_MATURE_YEAR = last_full_year() - 1      # years after this use model-expected claims (P1-12: a part year is never mature)
ADMIN_RATE = admin_rate()      # 0 unless [business] include_admin
RISK_MARGIN = S.config["business"]["risk_margin_rate"]
import credibility as cred
KEYS = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "POLICY_YEAR"]

# ---- load -----------------------------------------------------------------
ep = pd.read_csv(FACTS / "fact_earned_premium.csv",
                 usecols=KEYS + ["EARNED_PREMIUM"], encoding_errors="replace")
pp = pd.read_csv(FACTS / "fact_policy_pricing.csv",
                 usecols=KEYS + ["POLICY_NO", "EXPOSURE_YEARS", "COMMISSION",
                                 "pure_premium_period", "expected_frequency_period", "charged_premium"],
                 encoding_errors="replace")
# Model claims only on priced policies, the same rule as 09_profit_optimizer: zero-premium records
# (fleet headers, flat cancellations) get impossible model frequencies (12+ claims per year) and
# would add claims with no premium behind them.
unpriced = ~((pp.charged_premium > 0) & (pp.EXPOSURE_YEARS > 0))
pp.loc[unpriced, ["pure_premium_period", "expected_frequency_period"]] = 0.0
# Audit #6 (2026-12-06): the segment's exposure is car-years (fact_policy CAR_YEARS, plan H1), so a fleet policy
# counts its cars and frequency / pure premium per exposure are per car, like the GLMs. The policy-level
# EXPOSURE_YEARS (years of cover) stays as it is above for the unpriced rule.
cars = pd.read_csv(FACTS / "fact_policy.csv", usecols=["POLICY_NO", "POLICY_YEAR", "CAR_YEARS"],
                   encoding_errors="replace").drop_duplicates(["POLICY_NO", "POLICY_YEAR"])
pp = pp.merge(cars, on=["POLICY_NO", "POLICY_YEAR"], how="left")
if pp["CAR_YEARS"].isna().any():
    raise SystemExit(f"{pp['CAR_YEARS'].isna().sum()} priced policies have no CAR_YEARS in fact_policy: rerun step 01")
fc = pd.read_csv(FACTS / "fact_claim.csv",
                 usecols=["POLICY_NO", "POLICY_YEAR", "CLM_NO", "POLICY_MATCHED", "ULTIMATE_CLAIM", "RECOVERY_AMT"],
                 encoding_errors="replace")

# ---- aggregate per segment x policy year ----------------------------------
ep_g = ep.groupby(KEYS, as_index=False).EARNED_PREMIUM.sum()

pol_g = pp.groupby(KEYS, as_index=False).agg(
    POLICY_COUNT=("POLICY_NO", "size"),
    EXPOSURE_YEARS=("CAR_YEARS", "sum"),          # car-years (audit #6)
    COMMISSION_SUM=("COMMISSION", "sum"),
    MODEL_EXPECTED_CLAIMS=("pure_premium_period", "sum"),
    MODEL_EXPECTED_CLAIM_COUNT=("expected_frequency_period", "sum"),
)

matched = fc[fc.POLICY_MATCHED.astype(str).str.lower() == "true"]
pol_keys = pp[["POLICY_NO", "POLICY_YEAR", "ZONE", "CLASS_DESC", "POLICY_TYPE_DESC"]].drop_duplicates(["POLICY_NO", "POLICY_YEAR"])
clm = matched.merge(pol_keys, on=["POLICY_NO", "POLICY_YEAR"], how="inner")
clm_g = clm.groupby(KEYS, as_index=False).agg(
    ACTUAL_ULTIMATE_CLAIMS=("ULTIMATE_CLAIM", "sum"),
    ACTUAL_CLAIM_COUNT=("CLM_NO", "size"),
)

df = (ep_g.merge(pol_g, on=KEYS, how="outer")
          .merge(clm_g, on=KEYS, how="left"))
num = df.columns.difference(KEYS)
df[num] = df[num].fillna(0)

# ---- claims: ultimate from the reserving step (14), the same method for every year ----
# Recorded claims stay in ACTUAL_ULTIMATE_CLAIMS ("Reported Claims" in Power BI). Years before the
# current one are labelled "Actual developed" (mostly recorded); the current year on is a
# "Developed estimate" (step 07 reads the label to mark the Forecast chart's estimated months).
ult = pd.read_csv(FACTS / "fact_claims_ultimate.csv",
                  usecols=KEYS + ["ULTIMATE_CLAIMS", "ULTIMATE_CLAIM_COUNT"], encoding_errors="replace")
df = df.merge(ult.rename(columns={"ULTIMATE_CLAIMS": "RESERVED_CLAIMS"}), on=KEYS, how="left")
mature = df.POLICY_YEAR <= LATEST_MATURE_YEAR
df["CLAIMS_BASIS"] = np.where(mature, "Actual developed", "Developed estimate")
df["ULTIMATE_CLAIMS"] = np.maximum(df.RESERVED_CLAIMS.fillna(df.ACTUAL_ULTIMATE_CLAIMS), df.ACTUAL_ULTIMATE_CLAIMS)
df["CLAIM_COUNT"] = np.maximum(df.ULTIMATE_CLAIM_COUNT.fillna(df.ACTUAL_CLAIM_COUNT), df.ACTUAL_CLAIM_COUNT).round().astype(int)
# P1-11: Total Claims Amount = Paid + Outstanding + IBNR - Recovery received (recoveries.py). The developed claims
# above stay gross (triangles and IBNR are gross); the recovery received on the segment's claims is taken off
# here, so every ratio, result and price level below uses the manager's figure. 0 on a gross basis.
rec = recoveries.by_key(clm, KEYS, "ULTIMATE_CLAIM")
df = df.merge(rec, on=KEYS, how="left").fillna({"RECOVERY_RECEIVED": 0.0, "RECOVERY_ABOVE_CLAIM": 0.0})
df["ULTIMATE_CLAIMS_GROSS"] = df.ULTIMATE_CLAIMS
df["ULTIMATE_CLAIMS"] = df.ULTIMATE_CLAIMS_GROSS - df.RECOVERY_RECEIVED

# ---- derived columns (same formulas as the current table) -----------------
P = df.EARNED_PREMIUM
div = lambda a, b: np.where(b != 0, a / b.replace(0, np.nan), np.nan)
# P1-25: COMMISSION_SUM holds the commission deducted (0 when the premium is already after commission), as in
# step 01's fact_segment_performance, so the report never deducts commission the settings leave out
df["COMMISSION_SUM"] = commission_expense(df.COMMISSION_SUM)
df["ADMIN_EXPENSE"] = P * ADMIN_RATE
df["LOSS_RATIO"] = div(df.ULTIMATE_CLAIMS, P)
df["COMMISSION_RATIO"] = div(df.COMMISSION_SUM, P)
charged = commission_expense(df.COMMISSION_SUM)      # 0 when the premium is already after commission
df["EXPENSE_RATIO"] = div(charged + df.ADMIN_EXPENSE, P)
df["COMBINED_RATIO"] = df.LOSS_RATIO + df.EXPENSE_RATIO
df["UW_PROFIT"] = P - df.ULTIMATE_CLAIMS - charged - df.ADMIN_EXPENSE
df["PURE_PREMIUM_PER_YEAR"] = div(df.ULTIMATE_CLAIMS, df.EXPOSURE_YEARS)
df["AVG_PREMIUM_PER_POLICY"] = div(P, df.POLICY_COUNT)
df["BREAK_EVEN_TOTAL"] = (df.ULTIMATE_CLAIMS * (1 + RISK_MARGIN) + charged) / (1 - ADMIN_RATE)
df["BREAK_EVEN_PER_EXPOSURE"] = div(df.BREAK_EVEN_TOTAL, df.EXPOSURE_YEARS)
df["MAX_SAFE_DISCOUNT"] = 1 - div(df.BREAK_EVEN_TOTAL, P)
cr = df.COMBINED_RATIO
df["SAFE_ZONE_STATUS"] = safe_zone_status(cr)
# 2026-12-15: High / Low from the credibility the data measures (step 11's K, segment against its class, in earned
# premium): High when the segment's own year counts at least as much as its class's. Was Full / Partial at 30 / 10 claims
_ab = S.facts_dir / "fact_alert_basis.csv"
_k = float(pd.read_csv(_ab, usecols=["CRED_K"])["CRED_K"].iloc[0]) if _ab.exists() else np.nan
df["CREDIBILITY_FLAG"] = cred.level(cred.weight(df.EARNED_PREMIUM, _k))

cols = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "POLICY_YEAR",
        "EARNED_PREMIUM", "ULTIMATE_CLAIMS", "CLAIM_COUNT", "EXPOSURE_YEARS", "POLICY_COUNT",
        "COMMISSION_SUM", "LOSS_RATIO", "COMMISSION_RATIO", "ADMIN_EXPENSE", "EXPENSE_RATIO",
        "COMBINED_RATIO", "UW_PROFIT", "PURE_PREMIUM_PER_YEAR", "AVG_PREMIUM_PER_POLICY",
        "BREAK_EVEN_TOTAL", "BREAK_EVEN_PER_EXPOSURE", "MAX_SAFE_DISCOUNT",
        "SAFE_ZONE_STATUS", "CREDIBILITY_FLAG",
        "CLAIMS_BASIS", "ACTUAL_ULTIMATE_CLAIMS", "ACTUAL_CLAIM_COUNT",
        "MODEL_EXPECTED_CLAIMS", "MODEL_EXPECTED_CLAIM_COUNT",
        "ULTIMATE_CLAIMS_GROSS", "RECOVERY_RECEIVED", "RECOVERY_ABOVE_CLAIM"]      # P1-11
df = df[cols].sort_values(KEYS).reset_index(drop=True)

# ---- reconciliation: all years together must equal the old table ----------
old_path = FACTS / "fact_segment_performance.csv"
if old_path.exists():
    old = pd.read_csv(old_path, encoding_errors="replace")
    checks = {
        "EARNED_PREMIUM": (df.EARNED_PREMIUM.sum(), old.EARNED_PREMIUM.sum()),
        "ACTUAL claims (all years)": (df.ACTUAL_ULTIMATE_CLAIMS.sum(), old.ULTIMATE_CLAIMS.sum()),
        "ACTUAL claim count": (df.ACTUAL_CLAIM_COUNT.sum(), old.CLAIM_COUNT.sum()),
        "EXPOSURE_YEARS": (df.EXPOSURE_YEARS.sum(), old.EXPOSURE_YEARS.sum()),
        "POLICY_COUNT": (df.POLICY_COUNT.sum(), old.POLICY_COUNT.sum()),
        "COMMISSION_SUM": (df.COMMISSION_SUM.sum(), old.COMMISSION_SUM.sum()),
    }
    print("Reconciliation vs current fact_segment_performance (all years):")
    for k, (new, prev) in checks.items():
        ok = abs(new - prev) <= max(1.0, abs(prev) * 1e-9)
        print(f"  {'OK ' if ok else 'DIFF'}  {k:28s} new={new:,.2f}  old={prev:,.2f}")

out = FACTS / "fact_segment_performance_by_year.csv"
df.to_csv(out, index=False, encoding="utf-8")
print(f"\nWrote {len(df):,} rows -> {out}")
print(df.groupby(["POLICY_YEAR", "CLAIMS_BASIS"])[["EARNED_PREMIUM", "ULTIMATE_CLAIMS"]].sum()
        .assign(LOSS_RATIO=lambda t: t.ULTIMATE_CLAIMS / t.EARNED_PREMIUM).round(3).to_string())