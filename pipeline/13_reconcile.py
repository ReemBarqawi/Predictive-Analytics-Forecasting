"""
13_reconcile.py — the gate: stop the run when the numbers disagree (docs/METRIC_STANDARD.md §7).

Compares the tables Power BI loads with each other and with their sources. Every check is written
to 02_facts/fact_reconciliation.csv; any failure makes this step, and so the run, fail. Do not refresh
the report from a failed run.

Two amounts agree when they differ by no more than [reconcile] tolerance_sar, or tolerance_share of
the amount (the optimizer works from policy records, so it differs from the earned table by a few riyals).
"""
import sys

import numpy as np
import pandas as pd

import recoveries
from zone_mapping import UNSPECIFIED, report_uses_unspecified
from settings import S, company_renewal_rate, current_year, expected_claims_basis, year_basis, commission_expense, premium_after_commission, admin_rate, months_known, report_as_of

SEG = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC"]
TOL_SAR = S.config["reconcile"]["tolerance_sar"]
TOL_SHARE = S.config["reconcile"]["tolerance_share"]
results = []


def check(group, name, a, b, note=""):
    """a and b must agree within tolerance."""
    tolerance = max(TOL_SAR, TOL_SHARE * abs(b))
    results.append({"CHECK_GROUP": group, "CHECK": name, "VALUE_A": a, "VALUE_B": b, "DIFFERENCE": a - b,
                    "TOLERANCE": tolerance, "STATUS": "PASS" if abs(a - b) <= tolerance else "FAIL", "NOTE": note})


def check_true(group, name, ok, note=""):
    results.append({"CHECK_GROUP": group, "CHECK": name, "VALUE_A": float(bool(ok)), "VALUE_B": 1.0, "DIFFERENCE": 0.0 if ok else 1.0,
                    "TOLERANCE": 0.0, "STATUS": "PASS" if ok else "FAIL", "NOTE": note})


def check_segments(group, name, a, b):
    """Two per-segment series must cover the same segments and agree on each; reports the worst."""
    both = pd.concat([a.rename("A"), b.rename("B")], axis=1).fillna(0.0)
    if both.empty:                       # no segment on either side (e.g. a year with no business): they agree
        check_true(group, f"{name}: no segments on either side", True, "nothing to compare")
        return
    both["DIFF"] = (both["A"] - both["B"]).abs()
    worst = both["DIFF"].idxmax()
    check(group, f"{name}: worst segment", both.at[worst, "A"], both.at[worst, "B"], " | ".join(map(str, worst)))
    check(group, f"{name}: total", both["A"].sum(), both["B"].sum())


F = S.facts_dir
by_year = pd.read_csv(F / "fact_segment_performance_by_year.csv")
earned = pd.read_csv(F / "fact_earned_premium.csv", usecols=SEG + ["POLICY_YEAR", "MONTH_DATE", "EARNED_PREMIUM"], parse_dates=["MONTH_DATE"])
window = pd.read_csv(S.dims_dir / "dim_report_window.csv").iloc[0]
cutoff, current = current_year()
# P1-11: ULTIMATE_CLAIMS is net of the recovery received (recoveries.py); the reserving figures and the recorded
# claims stay gross, so they are compared with the gross column and the reported claims less their recovery
if "ULTIMATE_CLAIMS_GROSS" not in by_year:
    by_year["ULTIMATE_CLAIMS_GROSS"], by_year["RECOVERY_RECEIVED"], by_year["RECOVERY_ABOVE_CLAIM"] = by_year["ULTIMATE_CLAIMS"], 0.0, 0.0
by_year["REPORTED_NET"] = by_year["ACTUAL_ULTIMATE_CLAIMS"] - by_year["RECOVERY_RECEIVED"]
now = by_year[by_year["POLICY_YEAR"] == current].groupby(SEG).sum(numeric_only=True)
now = now[now["EARNED_PREMIUM"] > 0]
written_year = year_basis() == "written_year"
experience = expected_claims_basis() == "experience"

# ---- calendar: every step on the same year
run = pd.read_csv(F / "fact_optimizer_run.csv").iloc[0]
alerts = pd.read_csv(F / "fact_alert_basis.csv", parse_dates=["WINDOW_END"])
check_true("calendar", "Report window has the current year", int(window["CURRENT_YEAR"]) == current, f"data to {cutoff.date()}, current {current}")
check_true("calendar", "Forecast year follows it", int(window["FORECAST_YEAR"]) == current + 1)
check_true("calendar", "Optimizer prices the current year", int(run["policy_year"]) == current, f"optimizer {int(run['policy_year'])}")
check_true("calendar", "Target is the configured one", abs(float(run["target_combined_ratio"]) - S.config["business"]["target_combined_ratio"]) < 1e-9)

# ---- premium: segment results vs the earned table
for year, value in by_year.groupby("POLICY_YEAR")["EARNED_PREMIUM"].sum().items():
    check("premium", f"Policy year {year}: segment results = earned table", value, earned.loc[earned["POLICY_YEAR"] == year, "EARNED_PREMIUM"].sum())

# ---- claims
claims = pd.read_csv(F / "fact_claim.csv", usecols=["POLICY_YEAR", "ULTIMATE_CLAIM", "POLICY_MATCHED", "TOTAL_PAID", "RECOVERY_AMT"])
matched = claims[claims["POLICY_MATCHED"].astype(str).str.lower() == "true"].copy()
matched["RECOVERY"] = recoveries.received(matched, "ULTIMATE_CLAIM")
report_years = range(int(window["FIRST_YEAR"]), current + 1)
for year in report_years:
    row = by_year[by_year["POLICY_YEAR"] == year]
    reported = row["ACTUAL_ULTIMATE_CLAIMS"].sum()
    check("claims", f"Policy year {year}: reported = claim table", reported, matched.loc[matched["POLICY_YEAR"] == year, "ULTIMATE_CLAIM"].sum())
    check_true("claims", f"Policy year {year}: ultimate is not below reported", row["ULTIMATE_CLAIMS_GROSS"].sum() >= reported - TOL_SAR,
               f"ultimate {row['ULTIMATE_CLAIMS_GROSS'].sum():,.0f}, reported {reported:,.0f} (before recovery)")
    # P1-11: Total Claims Amount = Paid + Outstanding + IBNR - Recovery received, the claims' own recovery
    check("claims", f"Policy year {year}: recovery = the claim table's (capped at each claim)", row["RECOVERY_RECEIVED"].sum(),
          matched.loc[matched["POLICY_YEAR"] == year, "RECOVERY"].sum())
    check("claims", f"Policy year {year}: claims = gross - recovery", row["ULTIMATE_CLAIMS"].sum(),
          row["ULTIMATE_CLAIMS_GROSS"].sum() - row["RECOVERY_RECEIVED"].sum())
    result = row["EARNED_PREMIUM"].sum() - row["ULTIMATE_CLAIMS"].sum() - commission_expense(row["COMMISSION_SUM"].sum()) - row["ADMIN_EXPENSE"].sum()
    check("claims", f"Policy year {year}: result = premium - claims - expenses", row["UW_PROFIT"].sum(), result)

# ---- P1-11: recovery never above the claims it comes off; what the cap left out is reported, not hidden
check_true("claims", "Recovery is never above the gross claims", bool((by_year["RECOVERY_RECEIVED"] <= by_year["ULTIMATE_CLAIMS_GROSS"] + TOL_SAR).all()))
check_true("claims", f"Claims basis: {recoveries.basis()}", True,
           f"recovery received {by_year['RECOVERY_RECEIVED'].sum():,.0f}; above its claims and left out (cap) "
           f"{by_year['RECOVERY_ABOVE_CLAIM'].sum():,.0f} - DBA question")

# ---- zones
zones = pd.read_csv(S.dims_dir / "dim_zone.csv")
check_true("zones", "Every segment's zone is in dim_zone", set(by_year["ZONE"]) <= set(zones["ZONE"]), str(sorted(set(by_year["ZONE"]) - set(zones["ZONE"]))))
known = zones[zones["OFFICE_NAME"] != UNSPECIFIED]
check_true("zones", "No office without a location", known["LATITUDE"].notna().all() and zones["ZONE"].notna().all())
# Plan 6a: rows with no office are filed under "Unspecified", listed in dim_zone only when the report uses it
check_true("zones", f"dim_zone lists \"{UNSPECIFIED}\" only when a report row uses it",
           (zones["OFFICE_NAME"] == UNSPECIFIED).any() == report_uses_unspecified(F))
for name in ("fact_claim_report.csv", "fact_line_claim_report.csv"):
    if (F / name).exists():
        office = pd.read_csv(F / name, usecols=["OFFICE_NAME"])["OFFICE_NAME"]
        check_true("zones", f"{name}: every claim's office is in dim_zone (no (Blank) zone)",
                   office.isin(zones["OFFICE_NAME"]).all(), f"{int((~office.isin(zones['OFFICE_NAME'])).sum()):,} not")
all_claims = pd.read_csv(F / "fact_claim.csv", usecols=["OFFICE_NAME", "ULTIMATE_CLAIM", "POLICY_YEAR"])
none = all_claims[all_claims["OFFICE_NAME"].isna() | (all_claims["OFFICE_NAME"] == UNSPECIFIED)]
in_report = none["POLICY_YEAR"].between(int(window["FIRST_YEAR"]), current)
check_true("zones", f"Claims with no office (filed under \"{UNSPECIFIED}\"): count only", True,
           f"{len(none):,} of {len(all_claims):,} motor claims, SAR {none['ULTIMATE_CLAIM'].sum():,.0f}; "
           f"{int(in_report.sum()):,} in the report years" + (f"; years {', '.join(map(str, sorted(none['POLICY_YEAR'].unique())[:8]))}" if len(none) else ""))
segment_rows = by_year[by_year["ZONE"] == UNSPECIFIED]
check_true("zones", f"Segment rows with no zone (\"{UNSPECIFIED}\"): count only", True,
           f"{len(segment_rows):,} motor segment rows, premium SAR {segment_rows['EARNED_PREMIUM'].sum():,.0f}")

# ---- levers: same book as segment results
levers_all = pd.read_csv(F / "fact_lever_allocation.csv")
levers = (levers_all[levers_all["BOOK"] == "Motor"] if "BOOK" in levers_all else levers_all).set_index(SEG)
check_segments("levers", "Premium", levers["baseline_earned_premium"], now["EARNED_PREMIUM"])
check_segments("levers", "Claims", levers["baseline_ultimate_claims"], now["ULTIMATE_CLAIMS"])

# ---- optimizer: its today book = segment results
renewal = company_renewal_rate()       # 2026-12-14: the fallback step 09 uses (was the typed baseline_renewal)
rates_path = F / "fact_renewal_rates.csv"
if rates_path.exists():       # E1: each segment's measured renewal rate (step 17), as the optimizer uses it
    rates = pd.read_csv(rates_path)
    renewal = rates.set_index(SEG)["RENEWAL_RATE"].reindex(now.index).fillna(float(rates["PORTFOLIO_RATE"].iloc[0]))
# P1-10: step 09 scales each motor segment's renewing book to the Forecast page's renewals (fact_renewal_alignment)
align_path = F / "fact_renewal_alignment.csv"
ren_scale = (pd.read_csv(align_path).set_index(SEG)["SCALE"] if align_path.exists() else pd.Series(dtype=float))
renewal = renewal * ren_scale.reindex(now.index).fillna(1.0) if len(ren_scale) else renewal
# 6b: step 09 puts each class's no-change book on the Forecast page's next 12 months (fact_forecast_alignment): a
# claims factor per class, and the renewing book scaled down only where renewals alone pass the forecast premium
fa_path = F / "fact_forecast_alignment.csv"
fa = pd.read_csv(fa_path) if fa_path.exists() else pd.DataFrame(columns=["BOOK", "CLASS_DESC", "REN_FACTOR", "CLAIMS_FACTOR", "NB_AFTER"])


def class_factor(index, book, col):
    """6b: the alignment factor of each segment's class in `book` (1 where the class was not aligned)."""
    f = fa[fa["BOOK"] == book].set_index("CLASS_DESC")[col]
    return pd.Series(index.get_level_values("CLASS_DESC").map(f), index=index).astype(float).fillna(1.0)


renewal = renewal * class_factor(now.index, "Motor", "REN_FACTOR")
# 2026-12-15: with [pricing] segment_credibility = "data", step 09 prices each segment on its credibility-blended loss
# ratio (fact_segment_credibility.csv), each class x policy type keeping its total; the check expects the same
cred_path = F / "fact_segment_credibility.csv"
cred = (pd.read_csv(cred_path).set_index(SEG) if S.config.get("pricing", {}).get("segment_credibility") == "data"
        and cred_path.exists() else None)


def cred_factor(index):
    """Blended / own loss ratio per segment (1 without credibility, or where the segment has no own ratio)."""
    if cred is None:
        return pd.Series(1.0, index=index)
    f = (cred["ULTIMATE_LR"] / cred["OWN_LR"].replace(0, np.nan)).reindex(index)
    return f.fillna(1.0)
trend = float(pd.read_csv(F / "fact_trend_factor.csv")["TREND_FACTOR"].iloc[0]) if experience and (F / "fact_trend_factor.csv").exists() else 1.0
optimal = pd.read_csv(F / "fact_optimal_scenarios.csv")
books_opt = optimal[optimal["BOOK"] != "Motor"] if "BOOK" in optimal else optimal.iloc[0:0]
base = optimal[(optimal["sensitivity_case"] == "base")
               & ((optimal["BOOK"] == "Motor") if "BOOK" in optimal else True)].set_index(SEG)
# E4: the no-change book = renewals + new business. The renewal part is today's book x renewal (x trend for
# claims); the new-business part is the forecast's, split by segment (step 07)
ren = "nochange_renewal_" if "nochange_renewal_premium" in base else "nochange_"
if months_known() < 12:
    # P1-12: a part year. Step 09 prices the 12 months written to the as-of date, so its today book is checked
    # against those policies: premium, commission + admin on it, and claims at each segment's reserving loss
    # ratio over the book's policy years x trend (the model's own level where reserving has no row)
    as_of = report_as_of()
    pp = pd.read_csv(F / "fact_policy_pricing.csv", usecols=SEG + ["POLICY_YEAR", "POLICY_EFFECTIVE_DATE", "charged_premium",
                     "EXPOSURE_YEARS", "COMMISSION", "expected_frequency_per_year", "expected_severity"],
                     parse_dates=["POLICY_EFFECTIVE_DATE"], low_memory=False)
    pp = pp[(pp["POLICY_EFFECTIVE_DATE"] > as_of - pd.DateOffset(years=1)) & (pp["POLICY_EFFECTIVE_DATE"] <= as_of)
            & (pp["charged_premium"] > 0) & (pp["EXPOSURE_YEARS"] > 0)].dropna(subset=["expected_frequency_per_year", "expected_severity"])
    book_prem = pp.groupby(SEG)["charged_premium"].sum()
    model = (pp["EXPOSURE_YEARS"] * pp["expected_frequency_per_year"] * pp["expected_severity"]).groupby([pp[c] for c in SEG]).sum()
    ult = pd.read_csv(F / "fact_claims_ultimate.csv")
    ult = ult[ult["POLICY_YEAR"].isin(pp["POLICY_YEAR"].unique())]
    # P1-11: as step 09, less the recovery received
    ult = ult.merge(by_year.groupby(SEG + ["POLICY_YEAR"], as_index=False)["RECOVERY_RECEIVED"].sum(), on=SEG + ["POLICY_YEAR"], how="left")
    ult["ULTIMATE_CLAIMS"] = ult["ULTIMATE_CLAIMS"] - ult["RECOVERY_RECEIVED"].fillna(0.0)
    ult = ult.groupby(SEG)[["ULTIMATE_CLAIMS", "WRITTEN_PREMIUM"]].sum()
    lr = (ult["ULTIMATE_CLAIMS"] / ult["WRITTEN_PREMIUM"].replace(0, np.nan)).reindex(book_prem.index)
    if cred is not None:
        lr = cred["ULTIMATE_LR"].reindex(book_prem.index).fillna(lr)
    book_claims = (book_prem * lr * trend).where(lr.notna(), model.reindex(book_prem.index)) if experience else model
    admin = admin_rate()      # 0 unless [business] include_admin
    book_exp = commission_expense(pp.groupby(SEG)["COMMISSION"].sum().clip(lower=0)) + admin * book_prem
    rate_b = (rates.set_index(SEG)["RENEWAL_RATE"].reindex(base.index).fillna(float(rates["PORTFOLIO_RATE"].iloc[0]))
              if rates_path.exists() else renewal)
    rate_b = rate_b * ren_scale.reindex(base.index).fillna(1.0) if len(ren_scale) else rate_b
    rate_b = rate_b * class_factor(base.index, "Motor", "REN_FACTOR")
    note = f"book written {(as_of - pd.DateOffset(years=1)).date()} to {as_of.date()}"
    check_segments("optimizer", f"Today premium ({note})", base[f"{ren}premium"] / rate_b, book_prem)
    check_segments("optimizer", "Today claims (same book)", base[f"{ren}claims"] / (rate_b * class_factor(base.index, "Motor", "CLAIMS_FACTOR")), book_claims)
    check_segments("optimizer", "Today expenses (same book)", base[f"{ren}expenses"] / rate_b, book_exp)
else:
    check_segments("optimizer", "Today premium", base[f"{ren}premium"] / renewal, now["EARNED_PREMIUM"])
    check_segments("optimizer", "Today claims" + (" (credibility-blended)" if cred is not None else ""),
                   base[f"{ren}claims"] / (renewal * trend * class_factor(now.index, "Motor", "CLAIMS_FACTOR")),
                   now["ULTIMATE_CLAIMS"] * cred_factor(now.index))
    check_segments("optimizer", "Today expenses", base[f"{ren}expenses"] / renewal, commission_expense(now["COMMISSION_SUM"]) + now["ADMIN_EXPENSE"])
if "nochange_nb_premium" in base:
    check("optimizer", "No-change book = renewals + new business",
          base["nochange_premium"].sum(), (base["nochange_renewal_premium"] + base["nochange_nb_premium"]).sum())
    rf_path = F / "fact_renewal_forecast.csv"
    if align_path.exists() and rf_path.exists():
        rf = pd.read_csv(rf_path).set_index(SEG)["RENEWAL_PREMIUM"]
        check("optimizer", "Renewals at no change = the Forecast page's, on the priced segments (P1-10)",
              base["nochange_renewal_premium"].sum(),
              (rf.reindex(base.index).fillna(0.0) * class_factor(base.index, "Motor", "REN_FACTOR")).sum())
    nb_path = F / "fact_new_business.csv"
    if (fa["BOOK"] == "Motor").any():         # 6b: new business = each class's forecast premium less its renewals
        check("optimizer", "New business at no change = forecast premium less renewals, per class (6b)",
              base["nochange_nb_premium"].sum(), fa.loc[fa["BOOK"] == "Motor", "NB_AFTER"].sum())
    elif nb_path.exists():
        nb = pd.read_csv(nb_path).set_index(SEG)["NB_PREMIUM"]
        priced = nb.reindex(base.index).fillna(0.0)
        check("optimizer", "New business at no change = the forecast's, on the priced segments",
              base["nochange_nb_premium"].sum(), priced.sum())
scenarios = pd.read_csv(F / "fact_scenario_results.csv", usecols=["segment_id", "sensitivity_case", "premium_change", "scenario_premium"])
scenarios["PRICE"] = scenarios["premium_change"].round(4)
picked = optimal.assign(PRICE=optimal["optimal_premium_change"].round(4)).merge(scenarios, on=["segment_id", "sensitivity_case", "PRICE"], how="left")
check_true("optimizer", "Every recommended price is a calculated scenario", picked["scenario_premium"].notna().all())
check("optimizer", "Recommended premium = its scenario", picked["optimal_premium"].sum(), picked["scenario_premium"].sum())

# ---- optimizer, other lines' books (step 24's pricing book, each department priced on its own)
if len(books_opt):
    lb = pd.read_csv(F / "fact_line_policy_pricing.csv")
    yrs = pd.read_csv(F / "fact_optimizer_books.csv").set_index("BOOK")
    lr_path = F / "fact_line_renewal_rates.csv"
    lrates = pd.read_csv(lr_path) if lr_path.exists() else pd.DataFrame(columns=["BOOK"] + SEG + ["RENEWAL_RATE"])
    lnb = pd.read_csv(F / "fact_line_new_business.csv")
    for book, ob in books_opt[books_opt["sensitivity_case"] == "base"].groupby("BOOK"):
        yr = int(yrs.loc[book, "POLICY_YEAR"])
        if months_known() < 12 and "POLICY_EFFECTIVE_DATE" in lb:      # P1-12: the same 12 months as step 09
            eff = pd.to_datetime(lb["POLICY_EFFECTIVE_DATE"], errors="coerce"); as_of = report_as_of()
            inbook = (eff > as_of - pd.DateOffset(years=1)) & (eff <= as_of)
        else:
            inbook = lb["POLICY_YEAR"] == yr
        pb = lb[(lb["BOOK"] == book) & inbook & (lb["charged_premium"] > 0) & (lb["EXPOSURE_YEARS"] > 0)]
        ob = ob.set_index(SEG)
        own = lrates[lrates["BOOK"] == book]        # as the optimizer: a segment without a rate takes its book's
        fill = float(own["PORTFOLIO_RATE"].iloc[0]) if len(own) else company_renewal_rate()
        p0 = own.set_index(SEG)["RENEWAL_RATE"].reindex(ob.index).astype(float).fillna(fill)
        p0 = p0 * class_factor(ob.index, book, "REN_FACTOR")
        check_segments("optimizer " + book, f"Today premium ({yr}) = its pricing book", ob["nochange_renewal_premium"] / p0,
                       pb.groupby(SEG)["charged_premium"].sum())
        check_segments("optimizer " + book, f"Today claims ({yr}) = its pricing book", ob["nochange_renewal_claims"] / (p0 * class_factor(ob.index, book, "CLAIMS_FACTOR")),
                       (pb["pure_premium_per_year"] * pb["EXPOSURE_YEARS"]).groupby([pb[c] for c in SEG]).sum())
        nbb = lnb[lnb["BOOK"] == book].set_index(SEG)["NB_PREMIUM"].reindex(ob.index).fillna(0.0)
        if (fa["BOOK"] == book).any():
            check("optimizer " + book, "New business at no change = forecast premium less renewals, per class (6b)",
                  ob["nochange_nb_premium"].sum(), fa.loc[fa["BOOK"] == book, "NB_AFTER"].sum())
        else:
            check("optimizer " + book, "New business at no change = step 24's", ob["nochange_nb_premium"].sum(), nbb.sum())

# 6b: every aligned class's no-change book = the Forecast page's next 12 months (large claims as their spread)
if len(fa):
    nc = optimal[optimal["sensitivity_case"] == "base"].groupby(["BOOK", "CLASS_DESC"])[["nochange_premium", "nochange_claims"]].sum()
    for r in fa[fa["STATUS"] != "kept: no forecast premium"].itertuples():
        got = nc.loc[(r.BOOK, r.CLASS_DESC)] if (r.BOOK, r.CLASS_DESC) in nc.index else pd.Series({"nochange_premium": 0.0, "nochange_claims": 0.0})
        check("optimizer " + r.BOOK, f"{r.CLASS_DESC}: no-change premium = the Forecast page's 12 months (6b)", got["nochange_premium"], r.FORECAST_PREMIUM)
        if r.FORECAST_CLAIMS == r.FORECAST_CLAIMS:
            check("optimizer " + r.BOOK, f"{r.CLASS_DESC}: no-change claims = the Forecast page's 12 months (6b)", got["nochange_claims"], r.FORECAST_CLAIMS)

# ---- forecast page
forecast = pd.read_csv(F / "fact_forecast_seasonal.csv", parse_dates=["MONTH_DATE"])
actual = forecast[forecast["PERIOD_TYPE"] == "actual"]
ahead = forecast[(forecast["PERIOD_TYPE"] == "forecast") & (forecast["FORECAST_HORIZON"] == "12M")]
check_true("forecast", "Forecast has 12 months", len(ahead) == 12, f"{len(ahead)} months")
# Cards = chart: each horizon's card is the first months of the same 12-month line
line = ahead.sort_values("MONTH_DATE")
for h in ("3M", "6M"):
    card = forecast[(forecast["PERIOD_TYPE"] == "forecast") & (forecast["FORECAST_HORIZON"] == h)]
    n = int(h[:-1])
    for col, name in (("FORECAST_PREMIUM", "premium"), ("FORECAST_CLAIMS", "claims")):
        check("forecast", f"{h} card {name} = first {n} months of the chart", card[col].sum(), line[col].head(n).sum())
# Every forecast month sits inside its own P10-P90 band
for value, low, high in (("FORECAST_PREMIUM", "PREMIUM_P10", "PREMIUM_P90"), ("FORECAST_CLAIMS", "CLAIMS_P10", "CLAIMS_P90"),
                         ("FORECAST_LOSS_RATIO", "LOSS_RATIO_P10", "LOSS_RATIO_P90")):
    if low in ahead:
        inside = ahead[value].between(ahead[low] - 1e-9, ahead[high] + 1e-9)
        check_true("forecast", f"Forecast {value.split('_', 1)[1].lower().replace('_', ' ')} inside its band every month",
                   inside.all(), f"{int((~inside).sum())} months outside")
# Part of motor on the page (step 07): the classes' rows add up to the book's, month by month
if (F / "fact_forecast_motor_class.csv").exists():
    mc = pd.read_csv(F / "fact_forecast_motor_class.csv", parse_dates=["MONTH_DATE"])
    key, cols = ["FORECAST_HORIZON", "MONTH_DATE"], ["FORECAST_PREMIUM", "FORECAST_CLAIMS", "FORECAST_CLAIM_COUNT"]
    book = forecast[forecast["PERIOD_TYPE"] == "forecast"].groupby(key)[cols].sum()
    parts = mc[mc["PERIOD_TYPE"] == "forecast"].groupby(key)[cols].sum().reindex(book.index)
    for col in cols:
        gap = (parts[col] - book[col]).abs().max()
        check_true("forecast", f"Motor classes' forecast {col.split('_', 1)[1].lower().replace('_', ' ')} = the book's every month",
                   bool(gap <= TOL_SAR), f"largest gap {gap:,.2f}")
    mca = mc[mc["PERIOD_TYPE"] == "actual"]
    for year, g in mca.groupby(mca["MONTH_DATE"].dt.year):
        if g["MONTH_DATE"].nunique() == 12 and year in report_years:
            row = by_year[by_year["POLICY_YEAR"] == year]
            check("forecast", f"{year}: motor classes' months of premium = segment results", g["FORECAST_PREMIUM"].sum(), row["EARNED_PREMIUM"].sum())
            check("forecast", f"{year}: motor classes' months of claims = segment results", g["FORECAST_CLAIMS"].sum(), row["ULTIMATE_CLAIMS"].sum())
if written_year:
    known = pd.read_csv(F / "fact_forecast_known.csv", parse_dates=["MONTH_DATE"])
    for year, g in actual.groupby(actual["MONTH_DATE"].dt.year):
        if len(g) == 12 and year in report_years:
            row = by_year[by_year["POLICY_YEAR"] == year]
            check("forecast", f"{year}: 12 months of premium = segment results", g["FORECAST_PREMIUM"].sum(), row["EARNED_PREMIUM"].sum())
            check("forecast", f"{year}: 12 months of claims = segment results", g["FORECAST_CLAIMS"].sum(), row["ULTIMATE_CLAIMS"].sum())
            check("forecast", f"{year}: 12 months of recorded claims = reported claims less recovery", known.loc[known["MONTH_DATE"].dt.year == year, "RECORDED_CLAIMS"].sum(), row["REPORTED_NET"].sum())
    months = actual.merge(known, on="MONTH_DATE")
    below = months[months["FORECAST_CLAIMS"] < months["RECORDED_CLAIMS"] - TOL_SAR]
    check_true("forecast", "No month's claims sit below its recorded claims", below.empty, f"{len(below)} months below")
    last = actual["MONTH_DATE"].max()
    if experience and last.year == current and last.month == 12:
        recent = actual[actual["MONTH_DATE"].dt.year == current]
        wanted = trend * recent["FORECAST_CLAIMS"].sum() / recent["FORECAST_PREMIUM"].sum()
        have = ahead["FORECAST_CLAIMS"].sum() / ahead["FORECAST_PREMIUM"].sum()
        check("forecast", "Next-year loss ratio x 1M = current x trend", have * 1e6, wanted * 1e6)

# ---- alerts: results so far on the same policies, and the estimate built from them
if written_year and len(alerts):
    # Over the alerts' own 12 months (step 11 drops a last month whose claims are not yet fully reported), each
    # policy year's premium earned inside that year, as the alerts count it
    w0, w1 = pd.Timestamp(alerts["WINDOW_START"].iloc[0]), pd.Timestamp(alerts["WINDOW_END"].iloc[0])
    inside = earned[earned["MONTH_DATE"].between(w0, w1) & (earned["MONTH_DATE"].dt.year == earned["POLICY_YEAR"])]
    check("alerts", "In-year premium = earned table (alerts' window)", alerts["EP_L12"].sum(),
          inside["EARNED_PREMIUM"].sum(), str(alerts["WINDOW_LABEL"].iloc[0]))

# ---- reserving: the one source of ultimate claims (step 14)
reserve = pd.read_csv(F / "fact_claims_ultimate.csv")
check("reserving", "Reported + still to come = ultimate (all years)",
      (reserve["REPORTED_CLAIMS"] + reserve["STILL_TO_COME"]).sum(), reserve["ULTIMATE_CLAIMS"].sum())
check_true("reserving", "Ultimate is never below reported", (reserve["STILL_TO_COME"] >= -TOL_SAR).all())
for year in report_years:
    r_year = reserve[reserve["POLICY_YEAR"] == year].groupby(SEG)["ULTIMATE_CLAIMS"].sum()
    s_year = by_year[by_year["POLICY_YEAR"] == year].groupby(SEG)["ULTIMATE_CLAIMS_GROSS"].sum()      # reserving is before recovery
    check_segments("reserving", f"Policy year {year}: segment claims = reserving", s_year[s_year != 0], r_year[r_year != 0])

# ---- report copies Power BI loads
claim_copy = pd.read_csv(F / "fact_claim_report.csv", usecols=["POLICY_YEAR", "ULTIMATE_CLAIM", "POLICY_MATCHED"])
if written_year:
    copy_now = claim_copy[claim_copy["POLICY_MATCHED"].astype(str).str.lower() == "true"]["ULTIMATE_CLAIM"].sum()
    check("report copies", "Claim copy = reported claims of the current year", copy_now, now["ACTUAL_ULTIMATE_CLAIMS"].sum())

# ---- bridge to finance's calendar-year premium
own = earned[earned["POLICY_YEAR"] == current]
calendar = earned[earned["MONTH_DATE"].dt.year == current]["EARNED_PREMIUM"].sum()
outside = own[own["MONTH_DATE"].dt.year != current]["EARNED_PREMIUM"].sum()
earlier = earned[(earned["POLICY_YEAR"] != current) & (earned["MONTH_DATE"].dt.year == current)]["EARNED_PREMIUM"].sum()
check("bridge", "Written - earned outside the year + other policies' earned in it = calendar earned",
      own["EARNED_PREMIUM"].sum() - outside + earlier, calendar, f"{own['EARNED_PREMIUM'].sum():,.0f} - {outside:,.0f} + {earlier:,.0f}")

# ---- other lines (steps 20-21), only when their extract exists: everything extracted is either used or left
# out with a reason, pricing uses only what was kept, and a line without claims has no loss ratio or price
if (F / "fact_line_quality.csv").exists():
    lq = pd.read_csv(F / "fact_line_quality.csv")
    lp = pd.read_parquet(F / "fact_line_policy.parquet")
    lc = pd.read_parquet(F / "fact_line_claim.parquet", columns=["INCURRED", "EXCLUDE_REASON"])
    raw_p = pd.read_parquet(S.raw_dir / "lines_policies.parquet", columns=["TOTAL_PREMIUM", "COMMISSION"])
    if premium_after_commission():
        raw_p["TOTAL_PREMIUM"] = pd.to_numeric(raw_p["TOTAL_PREMIUM"]) - pd.to_numeric(raw_p["COMMISSION"]).fillna(0.0)
    raw_c = pd.read_parquet(S.raw_dir / "lines_claims.parquet", columns=["CLM_NO"])
    check("other lines", "Premium extracted = quality table", float(raw_p["TOTAL_PREMIUM"].sum()), lq["PREMIUM"].sum())
    check("other lines", "Policies extracted = policy table", float(len(raw_p)), float(len(lp)))
    check("other lines", "Claims extracted = quality table", float(len(raw_c)), lq["CLAIMS"].sum())
    check("other lines", "Premium kept = quality table's used premium",
          lp.loc[lp["EXCLUDE_REASON"] == "", "TOTAL_PREMIUM"].sum(), lq["PREMIUM_USED"].sum())
    check("other lines", "Incurred kept = quality table's used incurred",
          lc.loc[lc["EXCLUDE_REASON"] == "", "INCURRED"].sum(), lq["INCURRED_USED"].sum())
    if (F / "fact_line_pricing.csv").exists():
        lpr = pd.read_csv(F / "fact_line_pricing.csv")
        lex = pd.read_csv(F / "fact_line_experience.csv")
        check("other lines", "Premium priced = used experience years' premium", lpr["PREMIUM"].sum(),
              lex.loc[lex["USED"], "PREMIUM_USED"].sum())
        check_true("other lines", "Every class extracted has a pricing row",
                   set(map(tuple, lq[["DEPARTMENT", "CLASS_DESC"]].drop_duplicates().to_numpy()))
                   == set(map(tuple, lpr[["DEPARTMENT", "CLASS_DESC"]].to_numpy())))
        check_true("other lines", "Credibility between 0 and 1", lpr["CREDIBILITY_Z"].dropna().between(0, 1).all())
        if (F / "fact_line_segment_performance_by_year.csv").exists():
            lseg = pd.read_csv(F / "fact_line_segment_performance_by_year.csv")
            check("other lines", "Segment results premium = quality table's used premium",
                  lseg["EARNED_PREMIUM"].sum(), lq["PREMIUM_USED"].sum())
            check("other lines", "Segment results claims = quality table's used incurred",
                  lseg["ACTUAL_ULTIMATE_CLAIMS"].sum(), lq["INCURRED_USED"].sum())
            if "ULTIMATE_CLAIMS_GROSS" in lseg:      # P1-11: claims = gross - recovery received
                check("other lines", "Segment results claims = gross - recovery", lseg["ULTIMATE_CLAIMS"].sum(),
                      lseg["ULTIMATE_CLAIMS_GROSS"].sum() - lseg["RECOVERY_RECEIVED"].sum())
        none = lpr[lpr["STATUS"] == "no claims data"]
        check_true("other lines", "No claims data: no loss ratio or price",
                   none[["LOSS_RATIO", "INDICATED_CHANGE"]].isna().all().all(), f"{len(none)} class(es)")
    if (F / "fact_line_forecast.csv").exists():                   # step 22, the Forecast page for these lines
        lf = pd.read_csv(F / "fact_line_forecast.csv")
        lm = pd.read_csv(F / "fact_line_forecast_method.csv")
        fc = lf[lf["PERIOD_TYPE"] == "forecast"].sort_values("MONTH_DATE")
        on = set(lm.loc[lm["STATUS"].str.startswith("forecast"), "CLASS_DESC"])
        check_true("other lines forecast", "Every class with a forecast has 12 months at each horizon, none without",
                   set(fc["CLASS_DESC"]) == on and all(
                       (fc[fc["CLASS_DESC"] == c_].groupby("FORECAST_HORIZON").size().to_dict() == {"3M": 3, "6M": 6, "12M": 12})
                       for c_ in on), f"{len(on)} classes")
        for col in ("FORECAST_PREMIUM", "FORECAST_CLAIMS"):
            first = {h: fc[fc["FORECAST_HORIZON"] == "12M"].groupby("CLASS_DESC").head(int(h[:-1]))[col].sum()
                     for h in ("3M", "6M")}
            for h, v in first.items():
                check("other lines forecast", f"{h} card = first {h[:-1]} months of the 12-month line ({col})",
                      fc.loc[fc["FORECAST_HORIZON"] == h, col].sum(), v)
        check("other lines forecast", "12M forecast premium = method table", fc.loc[fc["FORECAST_HORIZON"] == "12M",
              "FORECAST_PREMIUM"].sum(), lm["PREMIUM_12M"].sum())
        b = fc.dropna(subset=["PREMIUM_P10", "PREMIUM_P90"])
        check_true("other lines forecast", "Every forecast month inside its premium band",
                   ((b["PREMIUM_P10"] <= b["FORECAST_PREMIUM"] + 1e-6) & (b["FORECAST_PREMIUM"] <= b["PREMIUM_P90"] + 1e-6)).all(),
                   f"{len(b)} months")
        cr = lm[lm["CLAIMS_METHOD"] == "credibility loss ratio"]
        check("other lines forecast", "Credibility-method claims = premium x loss ratio",
              cr["CLAIMS_12M"].sum(), (cr["PREMIUM_12M"] * cr["LOSS_RATIO"]).sum())

# ---- other lines on the alert and lever pages (plan F6): each class at its own year (the report's Today Year)
lseg_path = F / "fact_line_segment_performance_by_year.csv"
if lseg_path.exists() and "BOOK" in levers_all:
    ls = pd.read_csv(lseg_path)
    ls = ls[ls["POLICY_YEAR"].between(current - 1, current) & (ls["EARNED_PREMIUM"] > 0)]
    ls = ls[ls["POLICY_YEAR"] == ls.groupby("CLASS_DESC")["POLICY_YEAR"].transform("max")]
    lv = levers_all[levers_all["BOOK"] != "Motor"].set_index(SEG)
    check_segments("other lines levers", "Premium = their segment results at each class's year",
                   lv["baseline_earned_premium"], ls.groupby(SEG)["EARNED_PREMIUM"].sum())
    check_segments("other lines levers", "Claims = their segment results at each class's year",
                   lv["baseline_ultimate_claims"], ls.groupby(SEG)["ULTIMATE_CLAIMS"].sum())
    lcr, lpr = F / "fact_line_claim_report.csv", F / "fact_line_policy_report.csv"
    if lcr.exists() and lpr.exists():
        lc = pd.read_csv(lcr)
        lp = pd.read_csv(lpr)
        # the same year's recorded claims and policies; a kept claim with no policy counts under "Unspecified"
        ls_all = pd.read_csv(lseg_path)
        ls_all = ls_all[ls_all.set_index(["CLASS_DESC", "POLICY_YEAR"]).index.isin(
            lp[["CLASS_DESC", "POLICY_YEAR"]].drop_duplicates().apply(tuple, axis=1))]
        check("other lines claim detail", "Claim detail = recorded claims of each class's year", lc["ULTIMATE_CLAIM"].sum(),
              ls_all["ACTUAL_ULTIMATE_CLAIMS"].sum())
        check("other lines claim detail", "Policy detail = policies of each class's year", float(len(lp)),
              float(ls_all["POLICY_COUNT"].sum()))
        check_true("other lines claim detail", "Their policy keys never collide with motor's",
                   pd.read_csv(F / "fact_claim_report.csv", usecols=["POLICY_NO"])["POLICY_NO"].astype("int64").max()
                   < lc["POLICY_NO"].min() if len(lc) else True)
        check_true("other lines claim detail", "Every claim carries its line's high-cost limit",
                   lc["HIGH_SEVERITY_LIMIT"].notna().all())
    lab = F / "fact_line_alert_basis.csv"
    if lab.exists():
        ab = pd.read_csv(lab, parse_dates=["WINDOW_START", "WINDOW_END"])
        written = pd.read_csv(lseg_path)
        for book, g in ab.groupby("BOOK"):
            yrs = range(g["WINDOW_START"].dt.year.min(), g["WINDOW_END"].dt.year.max() + 1)
            w = written[written["CLASS_DESC"].isin(g["CLASS_DESC"]) & written["POLICY_YEAR"].isin(yrs)]
            check_true("other lines alerts", f"{book}: in-year premium not above the written premium of its window's "
                       f"policy years ({yrs.start}-{yrs.stop - 1})", g["EP_L12"].sum() <= w["EARNED_PREMIUM"].sum() + 1,
                       f"{g['EP_L12'].sum():,.0f} vs {w['EARNED_PREMIUM'].sum():,.0f}")
        check_true("other lines alerts", "Credibility between 0 and 1", ab["CRED_Z"].between(0, 1).all())

# Large claims: what a line removes comes back to it (large_claims.py), unless a setting replaces the spread
for name in ("fact_large_claims_check.csv", "fact_line_large_claims_check.csv"):
    part = F / name.replace("fact_large_claims", "fact_claims_large").replace("fact_line_large_claims", "fact_line_claims_large").replace("_check", "")
    if not (F / name).exists() or not part.exists():
        continue
    book = "other lines" if "line" in name else "motor"
    by = pd.read_csv(F / name)
    by = by[~by["LINE"].isin(S.config.get("large_claims", {}).get("allowance", {}))].groupby("LINE")[["EXCESS", "SPREAD"]].sum()
    check_true("large claims", f"{book}: every line's removed claims = its claims charged back",
               (by["EXCESS"] - by["SPREAD"]).abs().le(1.0).all(), f"{by['EXCESS'].sum():,.0f} vs {by['SPREAD'].sum():,.0f}")
    ps = pd.read_csv(part)
    check("large claims", f"{book}: segments' charge = lines' charge", ps["LARGE_SPREAD"].sum(), pd.read_csv(F / name)["SPREAD"].sum())

table = pd.DataFrame(results)
table.to_csv(F / "fact_reconciliation.csv", index=False, encoding="utf-8")
failed = table[table["STATUS"] == "FAIL"]
print(f"  {len(table) - len(failed)} of {len(table)} checks pass; details in {F / 'fact_reconciliation.csv'}")
for r in failed.itertuples():
    print(f"  FAIL [{r.CHECK_GROUP}] {r.CHECK}: {r.VALUE_A:,.2f} vs {r.VALUE_B:,.2f} (difference {r.DIFFERENCE:,.2f}, allowed {r.TOLERANCE:,.2f}) {r.NOTE}")
if len(failed):
    sys.exit(f"Reconciliation failed: {len(failed)} check(s). Do not refresh the report from this run.")
