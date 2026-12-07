"""
tools/new_vs_renewal_lr.py
==========================
P1-9 evidence: are new customers cheaper or dearer risks than renewing ones? Actual loss ratio, claim frequency and
cost per claim of motor policies, new business against renewals, per segment and policy year.

The optimizer's decrease check (step 09) assumes who joins after a price cut (`risk_gamma`). This measures it.

  Renewal   every car of the policy was insured with us just before: the same VEHICLE_ID (chassis) had a cover
            ending from RENEW_BEFORE_DAYS before to RENEW_AFTER_DAYS after this cover starts (step 17's window)
  New       none of its cars was; "mixed" = some were (fleets), shown apart
  History   a car's earlier cover can only be seen inside the vehicle extract, so the extract's first policy year
            is left out (every car would look new)
  Claims    actual incurred (paid + case reserve) per policy, gross of recovery; premium written (TOTAL_PREMIUM);
            cancelled policies left out. Both books are compared inside the same policy year, so they are equally
            developed; the latest year is the least developed
  Spread    95% interval of the ratio new / renewal loss ratio by resampling policies (BOOTSTRAP draws)

Reads : <facts>/fact_vehicle.parquet, fact_policy.csv, fact_claim.csv
Writes: <facts>/fact_new_vs_renewal_lr.csv (segment x year, plus ALL rows)
Run   : python tools/new_vs_renewal_lr.py            (source from AMAN_SOURCE / config)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from settings import S  # noqa: E402

SEG = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC"]
RENEW_BEFORE_DAYS, RENEW_AFTER_DAYS = 30, 60     # step 17's renewal window (method constants)
BOOTSTRAP = 300                                   # method constant: resamples for the interval
MIN_CLAIMS = 30                                   # a row with fewer claims in either book is marked thin
RNG = np.random.default_rng(7)


def policy_kind() -> pd.DataFrame:
    """Each motor policy as new / renewal / mixed, from its cars' previous cover."""
    v = pd.read_parquet(S.facts_dir / "fact_vehicle.parquet",
                        columns=["VEHICLE_ID", "POLICY_NO", "POLICY_YEAR", "COVER_START", "COVER_END"])
    v = v.dropna(subset=["VEHICLE_ID", "COVER_START"])
    # one row per car and policy (a car listed twice on one policy would look renewed from itself)
    v = v.sort_values("COVER_START").drop_duplicates(["VEHICLE_ID", "POLICY_NO", "POLICY_YEAR"])
    v = v.sort_values(["VEHICLE_ID", "COVER_START", "POLICY_YEAR"])
    prev_end = v.groupby("VEHICLE_ID")["COVER_END"].shift(1)
    gap = (v["COVER_START"] - prev_end).dt.days       # this cover starts this many days after the previous one ends
    v["RENEWED_IN"] = gap.between(-RENEW_BEFORE_DAYS, RENEW_AFTER_DAYS).astype(int)
    first = int(v["POLICY_YEAR"].min())
    p = v[v["POLICY_YEAR"] > first].groupby(["POLICY_NO", "POLICY_YEAR"]).agg(
        CARS=("VEHICLE_ID", "size"), RENEWED_CARS=("RENEWED_IN", "sum")).reset_index()
    p["KIND"] = np.select([p["RENEWED_CARS"] == 0, p["RENEWED_CARS"] == p["CARS"]], ["new", "renewal"], "mixed")
    print(f"Vehicle extract: policy years {first}-{int(v['POLICY_YEAR'].max())}; {first} left out (no earlier "
          f"history). {len(p):,} policies classified: " + ", ".join(f"{k} {n:,}" for k, n in p["KIND"].value_counts().items()))
    return p


def ratio_interval(prem_new, clm_new, prem_ren, clm_ren) -> tuple[float, float]:
    """95% interval of LR(new) / LR(renewal), resampling policies inside each book."""
    if len(prem_new) < 2 or len(prem_ren) < 2:
        return np.nan, np.nan
    out = []
    for _ in range(BOOTSTRAP):
        i, j = RNG.integers(0, len(prem_new), len(prem_new)), RNG.integers(0, len(prem_ren), len(prem_ren))
        a, b = clm_new[i].sum() / prem_new[i].sum(), clm_ren[j].sum() / prem_ren[j].sum()
        out.append(a / b if b > 0 else np.nan)
    return tuple(np.nanpercentile(out, [2.5, 97.5]))


def summarise(d: pd.DataFrame, keys: dict) -> dict:
    row = dict(keys)
    for k in ("new", "renewal", "mixed"):
        x = d[d["KIND"] == k]
        row[f"{k}_policies"] = len(x)
        row[f"{k}_premium"] = x["PREMIUM"].sum()
        row[f"{k}_claims"] = x["CLAIMS"].sum()
        row[f"{k}_claim_count"] = int(x["CLAIM_COUNT"].sum())
        row[f"{k}_loss_ratio"] = x["CLAIMS"].sum() / x["PREMIUM"].sum() if x["PREMIUM"].sum() > 0 else np.nan
        row[f"{k}_frequency_per_car_year"] = x["CLAIM_COUNT"].sum() / x["CAR_YEARS"].sum() if x["CAR_YEARS"].sum() > 0 else np.nan
        row[f"{k}_cost_per_claim"] = x["CLAIMS"].sum() / x["CLAIM_COUNT"].sum() if x["CLAIM_COUNT"].sum() > 0 else np.nan
        row[f"{k}_premium_per_car_year"] = x["PREMIUM"].sum() / x["CAR_YEARS"].sum() if x["CAR_YEARS"].sum() > 0 else np.nan
    row["new_vs_renewal_lr"] = row["new_loss_ratio"] / row["renewal_loss_ratio"] if row["renewal_loss_ratio"] else np.nan
    n, r = d[d["KIND"] == "new"], d[d["KIND"] == "renewal"]
    row["ratio_low"], row["ratio_high"] = ratio_interval(n["PREMIUM"].to_numpy(), n["CLAIMS"].to_numpy(),
                                                         r["PREMIUM"].to_numpy(), r["CLAIMS"].to_numpy())
    row["thin"] = min(row["new_claim_count"], row["renewal_claim_count"]) < MIN_CLAIMS
    row["reading"] = ("too few claims" if row["thin"] else
                      "new customers cheaper" if row["ratio_high"] < 1 else
                      "new customers dearer" if row["ratio_low"] > 1 else "no clear difference")
    return row


def main() -> None:
    kind = policy_kind()
    pol = pd.read_csv(S.facts_dir / "fact_policy.csv", low_memory=False,
                      usecols=["POLICY_NO", "POLICY_YEAR", "IS_MOTOR", "IS_CANCELLED", "TOTAL_PREMIUM", "CAR_YEARS"] + SEG)
    pol = pol[pol["IS_MOTOR"] & ~pol["IS_CANCELLED"].fillna(False).astype(bool) & (pol["TOTAL_PREMIUM"] > 0)]
    pol = pol.drop_duplicates(["POLICY_NO", "POLICY_YEAR"]).rename(columns={"TOTAL_PREMIUM": "PREMIUM"})
    clm = pd.read_csv(S.facts_dir / "fact_claim.csv", low_memory=False, usecols=["POLICY_NO", "POLICY_YEAR", "INCURRED"])
    clm = clm.groupby(["POLICY_NO", "POLICY_YEAR"]).agg(CLAIMS=("INCURRED", "sum"), CLAIM_COUNT=("INCURRED", "size")).reset_index()
    for f in (pol, kind, clm):
        f["POLICY_NO"] = f["POLICY_NO"].astype(str)
    d = pol.merge(kind[["POLICY_NO", "POLICY_YEAR", "KIND"]], on=["POLICY_NO", "POLICY_YEAR"], how="inner")
    d = d.merge(clm, on=["POLICY_NO", "POLICY_YEAR"], how="left").fillna({"CLAIMS": 0.0, "CLAIM_COUNT": 0})
    print(f"Motor policies with a kind: {len(d):,} of {len(pol):,} "
          f"({d['PREMIUM'].sum() / pol[pol['POLICY_YEAR'].isin(d['POLICY_YEAR'].unique())]['PREMIUM'].sum():.1%} of premium "
          f"in those years)")

    rows = []
    for y, g in d.groupby("POLICY_YEAR"):
        rows.append(summarise(g, {"POLICY_YEAR": int(y), "ZONE": "ALL", "CLASS_DESC": "ALL", "POLICY_TYPE_DESC": "ALL"}))
        for key, s in g.groupby(SEG):
            rows.append(summarise(s, {"POLICY_YEAR": int(y), **dict(zip(SEG, key))}))
    for key, s in d.groupby(SEG):
        rows.append(summarise(s, {"POLICY_YEAR": "ALL", **dict(zip(SEG, key))}))
    rows.append(summarise(d, {"POLICY_YEAR": "ALL", "ZONE": "ALL", "CLASS_DESC": "ALL", "POLICY_TYPE_DESC": "ALL"}))
    out = pd.DataFrame(rows)
    out.to_csv(S.facts_dir / "fact_new_vs_renewal_lr.csv", index=False, encoding="utf-8")

    show = ["POLICY_YEAR", "ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "new_policies", "renewal_policies",
            "new_loss_ratio", "renewal_loss_ratio", "new_vs_renewal_lr", "ratio_low", "ratio_high", "reading"]
    pd.set_option("display.width", 250)
    print("\nAll motor, by policy year")
    print(out[(out["ZONE"] == "ALL")][show].round(3).to_string(index=False))
    print("\nPer segment, all years pooled")
    print(out[(out["POLICY_YEAR"] == "ALL") & (out["ZONE"] != "ALL")][show].round(3).to_string(index=False))
    print(f"\nWrote {S.facts_dir / 'fact_new_vs_renewal_lr.csv'}")


if __name__ == "__main__":
    main()
