"""
09_profit_optimizer.py  --  Phase 1 PROTOTYPE  (v0.3)
Constrained Retained-Portfolio Profit Optimization (Annualized Renewal Run-Rate)

Reads : SYNTHETIC_DSS_DATA/02_facts/fact_policy_pricing.csv
Writes: SYNTHETIC_DSS_DATA/02_facts/fact_scenario_results.csv
        SYNTHETIC_DSS_DATA/02_facts/fact_optimal_scenarios.csv
        SYNTHETIC_DSS_DATA/02_facts/fact_optimizer_run.csv   (run record)
        SYNTHETIC_DSS_DATA/02_facts/fact_floor_sensitivity.csv  (portfolio floor what-if)
        SYNTHETIC_DSS_DATA/02_facts/fact_forecast_alignment.csv (6b: no-change book per class vs the Forecast page)

Every number depends on the ASSUMPTIONS block below. Retention parameters are
ASSUMPTIONS (no renewal history exists) -- never present them as calibrated.

Changes in v0.2
  A. Diagnostics: premium coverage, portfolio retention, breach / step-down / no-feasible counts
  B. binding_constraint column: why the engine stopped at the chosen price
  C. 1% premium grid (was 11 coarse steps)
  D. Technical-price anchor: no segment priced above its technical premium + tolerance
  +  fact_optimal_scenarios now carries commission, admin, loss/expense ratio and the
     no-change baseline, so Power BI can read it alone

Books (2026-11-16): every line of business goes through this optimizer. The pricing-book contract is
fact_policy_pricing.csv's columns (step 03, motor) and fact_line_policy_pricing.csv (step 24, the other lines,
one book per department). Each book is priced on its own, with its own policy year, portfolio retention floor,
renewal rates (motor: fact_renewal_rates.csv; other lines: fact_line_renewal_rates.csv, else the company's measured rate)
and new business (fact_new_business.csv / fact_line_new_business.csv), so adding a line never moves another's
prices. Outputs carry BOOK; fact_optimizer_books.csv has one row per book.

Changes in v0.3
  E. Credibility fallback: segments under min_segment_policies are no longer skipped. They
     take the price chosen for ZONE x CLASS, else CLASS, and keep their own premium, claims
     and retention at that price. New columns: credibility_level, decision_source.
  F. Floor sensitivity: the portfolio retention floor is re-run at 80/82/85/88%
     -> fact_floor_sensitivity.csv (one row per case x floor).

P1-9 (2026-12-07)
  The price grid's limits come from config.toml ([optimizer] premium_change_min / max / grid_step).
2026-12-14: the limits come from the data (price_limits): the top is where the retention floor is lost in the
  weakest-reaction case; the bottom is the deeper of the win-back cut (the floor mirrored in customers, What-If range)
  and the cut past which no cut pays in the strongest-reaction case (optimizer). Only grid_step stays in config.toml.
  The decrease check's strongest believable reaction is the "high" sensitivity case (DSS_CONFIG SENSITIVITY_HIGH).
  "Grow": with reach_target and [pricing] allow_decreases, a segment at least decrease_headroom under target
  at no change may take the decrease with the most profit, if it stays under target and earns more than at no
  change (binding_constraint "grow"). A small segment takes its group's decrease only if it earns it itself.
"""
import os
import sys
import numpy as np
import pandas as pd

# ------------------------------------------------------------------ CONFIG
from renewal_link import policy_renewals
from settings import S, company_renewal_rate, is_motor, expected_claims_basis, commission_expense, admin_rate, current_year, months_known, report_as_of  # folders + motor classes for the active data source
BASE = str(S.facts_dir)
if len(sys.argv) > 1:               # allows: python pipeline/09_profit_optimizer.py <folder>
    BASE = sys.argv[1]

_o = S.config["optimizer"]
_p = S.config.get("pricing", {})


def price_grid(lo, hi, step):
    """C / P1-9: the prices tested, lo to hi in steps of `step` (config.toml [optimizer]); always holds 0."""
    n_lo, n_hi = int(np.floor(lo / step + 1e-9)), int(np.ceil(hi / step - 1e-9))
    return sorted({round(i * step, 4) for i in range(min(n_lo, 0), max(n_hi, 0) + 1)})


ASSUMPTIONS = {
    "model_version": "proto-0.3",
    "policy_year": None,            # None = latest complete POLICY_YEAR (see complete_years)
    # C. 1% steps; 2026-12-14: the limits come from the data (price_limits, set in main before any book runs)
    "premium_grid": None,
    # E1: each segment's renewal rate is measured by step 17 (fact_renewal_rates.csv); this is the
    # fallback for a book with no measured rates: 2026-12-14 the company's own measured rate (company_renewal_rate,
    # set in main), no longer a typed 90%. Kept here: the run record is read by position
    "baseline_renewal": None,
    # E2: the sensitivity cases' k were set against this renewal rate; k is rescaled to each segment's
    # measured rate so customers react to a price change as strongly as before (semi-elasticity
    # k x (1 - P0) at no change held fixed). Without it k=5 at 16% renewal would mean 6x the reaction.
    # 2026-12-14: no reference renewal any more (the sensitivities are "% of renewers lost at +10%"); kept as a
    # placeholder because the run record is read by position
    "price_reaction_reference_renewal": "none",
    # E4: "relative" = the floors are the share of no-change renewers kept; "absolute" = share of the book
    "floor_basis": _o.get("floor_basis", "absolute"),
    # P1-10 (2026-12-07): "forecast" = motor's no-change renewing premium equals the Forecast page's renewals (step 07,
    # fact_renewal_forecast.csv), each segment's renewing book scaled to it; "measured" = book x measured renewal rate
    "renewal_premium_basis": _o.get("renewal_premium_basis", "measured"),
    # 6b (2026-12-09): "forecast" = each class's no-change book (premium and claims) equals the Forecast page's next 12
    # months (align_to_forecast); "book" = the pricing book's own totals (as before)
    "nochange_basis": _o.get("nochange_basis", "book"),
    "sensitivity_cases": _o["sensitivity_cases"],
    "risk_gamma": _o["risk_gamma"],
    # P1-26 gap 3 (P2-8): how strongly new business reacts to price, as a share of the renewers' reaction
    # (1 = the same, as before; 0 = new business does not react). No quote data: a manager setting
    "nb_price_reaction": float(_o.get("nb_price_reaction", 1.0)),
    "admin_rate_of_baseline_premium": admin_rate(),   # fixed PER POLICY; 0 unless [business] include_admin
    # external shocks (independent of pricing decision): expected claims already carry the trend
    "ext_freq_trend": 0.0,
    "ext_severity_inflation": 0.0,
    "target_margin": _o["target_margin"],
    "tech_tolerance": _o["tech_tolerance"],
    "retention_floor": _o["retention_floor"],
    "portfolio_retention_floor": _o["portfolio_retention_floor"],
    "premium_change_min": None,       # 2026-12-14: price_limits (kept here: the run record is read by position)
    "premium_change_max": None,
    "min_profit_improvement": _o["min_profit_improvement"],
    # 2026-12-14 trial: [pricing] segment_credibility = "data" blends every segment's experience by credibility
    # measured from the data (credibility_blend), so no segment is too small to price itself
    "segment_credibility": _p.get("segment_credibility", "policies"),
    "min_segment_policies": 1 if _p.get("segment_credibility") == "data" else _o["min_segment_policies"],
    "target_combined_ratio": S.config["business"]["target_combined_ratio"],
    # H. [pricing] selection_rule in config.toml; decided for the demo, needs manager review
    "selection_rule": _p.get("selection_rule", "max_profit"),
    # P1-9 Grow: a segment well under target may take a decrease that raises its profit (reach_target only)
    "allow_decreases": bool(_p.get("allow_decreases", False)),
    # "data" (2026-12-16): well under target = more than twice the segment's own standard error under it
    "decrease_headroom": (_p.get("decrease_headroom", 0.05) if str(_p.get("decrease_headroom")) == "data"
                          else float(_p.get("decrease_headroom", 0.05))),
    # F. portfolio floors to compare (the selected one is portfolio_retention_floor)
    "floor_sensitivity": _o["floor_sensitivity"],
}
SEG = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC"]


# ------------------------------------------------------------------ DATA
def apply_expected_claims(df):
    """[pricing] expected_claims = "experience": scale each segment's policy costs so its claims equal its
    ultimate loss ratio for the priced policy year (step 14, reserving: the one source of ultimate claims)
    times the trend factor (step 07). The model keeps setting how cost splits between policies inside a
    segment; a segment without a reserving row keeps the model's level."""
    ultimate = os.path.join(BASE, "fact_claims_ultimate.csv")
    trend = os.path.join(BASE, "fact_trend_factor.csv")
    if expected_claims_basis() != "experience" or not (os.path.exists(ultimate) and os.path.exists(trend)):
        return df
    factor_trend = float(pd.read_csv(trend)["TREND_FACTOR"].iloc[0])
    model = df["EXPOSURE_YEARS"] * df["expected_frequency_per_year"] * df["expected_severity"]
    totals = pd.DataFrame({"MODEL": model.groupby([df[c] for c in SEG]).sum(),
                           "PREMIUM": df.groupby(SEG)["base_premium"].sum()}).reset_index()
    ult = pd.read_csv(ultimate)
    ult = ult[ult["POLICY_YEAR"].isin(df["POLICY_YEAR"].unique())]
    # P1-11: the manager's claims formula, less the recovery received (step 05's RECOVERY_RECEIVED, 0 on a gross basis)
    seg_path = os.path.join(BASE, "fact_segment_performance_by_year.csv")
    if os.path.exists(seg_path):
        rec = pd.read_csv(seg_path)
        if "RECOVERY_RECEIVED" in rec.columns:
            rec = rec.groupby(SEG + ["POLICY_YEAR"], as_index=False)["RECOVERY_RECEIVED"].sum()
            ult = ult.merge(rec, on=SEG + ["POLICY_YEAR"], how="left")
            ult["ULTIMATE_CLAIMS"] = ult["ULTIMATE_CLAIMS"] - ult["RECOVERY_RECEIVED"].fillna(0.0)
    ult = ult.groupby(SEG)[["ULTIMATE_CLAIMS", "WRITTEN_PREMIUM"]].sum()
    lr = (ult["ULTIMATE_CLAIMS"] / ult["WRITTEN_PREMIUM"].replace(0, np.nan)).rename("ULTIMATE_LR").reset_index()
    if ASSUMPTIONS["segment_credibility"] == "data":
        lr = credibility_blend(lr, ult, ultimate, int(df["POLICY_YEAR"].max()))
    totals = totals.merge(lr, on=SEG, how="left")
    totals["SCALE"] = (totals["PREMIUM"] * totals["ULTIMATE_LR"] * factor_trend / totals["MODEL"].replace(0, np.nan)).fillna(1.0)
    scale = df[SEG].merge(totals[SEG + ["SCALE"]], on=SEG, how="left")["SCALE"].to_numpy()
    print(f"Expected claims: {model.sum():,.0f} from the model -> {(model.to_numpy() * scale).sum():,.0f} on experience "
          f"(trend factor {factor_trend:.3f})")
    return df.assign(expected_severity=df["expected_severity"] * scale,
                     pure_premium_per_year=df["pure_premium_per_year"] * scale)


REL_SE: dict = {}            # segment_id -> relative standard error of its priced loss ratio (credibility_blend)
CRED_COLLECTIVE = ["CLASS_DESC", "POLICY_TYPE_DESC"]   # what a zone segment is compared with: its class x policy type
CRED_BOOTSTRAP = 200          # method constant: resamples of the years for each estimate's standard error


def _hier_credibility(h):
    """Hierarchical Buhlmann-Straub (segments inside zones) on h: one row per segment x policy year with Y (the segment's
    loss ratio / its class x type's that year) and w (weight). Returns (segments, zones, details) or None."""
    h = h[h["w"] > 0]
    if h.empty:
        return None
    seg = h.groupby(SEG).apply(lambda g: pd.Series({"w": g["w"].sum(), "Y": (g["w"] * g["Y"]).sum() / g["w"].sum(),
                                                     "n": len(g)}), include_groups=False).reset_index()
    if len(seg) < 2 or (seg["n"] - 1).sum() <= 0:
        return None
    h = h.merge(seg[SEG + ["Y"]].rename(columns={"Y": "Yi"}), on=SEG)
    sigma2 = float((h["w"] * (h["Y"] - h["Yi"]) ** 2).sum() / (seg["n"] - 1).sum())
    zn = seg.groupby("ZONE").apply(lambda g: pd.Series({"wz": g["w"].sum(), "Yz": (g["w"] * g["Y"]).sum() / g["w"].sum(),
                                                         "w2": (g["w"] ** 2).sum()}), include_groups=False)
    seg = seg.join(zn, on="ZONE")
    n_seg, n_zone = len(seg), len(zn)
    den_a = float((zn["wz"] - zn["w2"] / zn["wz"]).sum())
    a = (float((seg["w"] * (seg["Y"] - seg["Yz"]) ** 2).sum()) - (n_seg - n_zone) * sigma2) / den_a if den_a > 0 else 0.0
    if a > 0:      # segments inside a zone really differ: each gets a weight on its own figures
        seg["Z"] = seg["w"] / (seg["w"] + sigma2 / a)
        zz = seg.groupby("ZONE").apply(lambda g: pd.Series({"zeta": g["Z"].sum(),
                                                             "Yz": (g["Z"] * g["Y"]).sum() / g["Z"].sum()}),
                                       include_groups=False)
        zeta = float(zz["zeta"].sum())
        mu = float((zz["zeta"] * zz["Yz"]).sum() / zeta)
        den_b = zeta - float((zz["zeta"] ** 2).sum()) / zeta
        b = (float((zz["zeta"] * (zz["Yz"] - mu) ** 2).sum()) - (n_zone - 1) * a) / den_b if den_b > 0 else 0.0
        zz["ZONE_Z"] = zz["zeta"] / (zz["zeta"] + a / b) if b > 0 else 0.0
    else:          # they do not: segments take their zone's figure; is there a zone difference at all?
        a = 0.0
        seg["Z"] = 0.0
        zz = zn.rename(columns={"wz": "zeta"})[["zeta", "Yz"]].copy()
        wt = float(zz["zeta"].sum())
        mu = float((zz["zeta"] * zz["Yz"]).sum() / wt)
        den_b = wt - float((zz["zeta"] ** 2).sum()) / wt
        b = (float((zz["zeta"] * (zz["Yz"] - mu) ** 2).sum()) - (n_zone - 1) * sigma2) / den_b if den_b > 0 else 0.0
        zz["ZONE_Z"] = zz["zeta"] / (zz["zeta"] + sigma2 / b) if b > 0 else 0.0
    zz["ZONE_FACTOR"] = zz["ZONE_Z"] * zz["Yz"] + (1 - zz["ZONE_Z"]) * mu
    seg = seg.drop(columns=["Yz"]).join(zz[["ZONE_Z", "ZONE_FACTOR"]], on="ZONE")
    seg["EST"] = seg["Z"] * seg["Y"] + (1 - seg["Z"]) * seg["ZONE_FACTOR"]
    return seg.set_index(SEG), zz, {"sigma2": sigma2, "a": a, "b": b, "mu": mu}


def credibility_blend(lr, ult, ultimate_path, yr):
    """2026-12-15 trial ([pricing] segment_credibility = "data"): hierarchical Buhlmann-Straub credibility, every
    weight from the data, replacing the 30-policy cut-off (every segment prices itself) and the 1,082-claim standard.
    - Year by year a segment is compared with its class x policy type in the same year (Y = segment loss ratio / class x
      type loss ratio), so market-wide good and bad years (2021, 2023) are not counted as segment noise.
    - A year counts by premium x the share of its claims already developed (SHARE_CLAIMS_COST, step 14): a young year
      whose ultimate is mostly an estimate weighs less.
    - Two levels: a zone factor (a zone cheaper or dearer across its classes earns weight from all of them), then the
      segment inside its zone. Each weight = the data's year-to-year noise against the real differences.
    - Too little history to measure (no segment with two years): every segment takes its class x type, said in the log.
    A segment's priced-year loss ratio = its class x type's x its estimate, scaled so each class x type keeps its own
    total. A bootstrap over the years gives each estimate a standard error; a change from the last run of more than
    twice it is flagged. Writes fact_segment_credibility.csv."""
    hist = pd.read_csv(ultimate_path)
    hist = hist[(hist["POLICY_YEAR"] <= yr) & (hist["WRITTEN_PREMIUM"] > 0)].copy()
    cy = hist.groupby(CRED_COLLECTIVE + ["POLICY_YEAR"]).agg(CC=("ULTIMATE_CLAIMS", "sum"), CP=("WRITTEN_PREMIUM", "sum"),
                                                              NS=("ZONE", "size")).reset_index()
    hist = hist.merge(cy, on=CRED_COLLECTIVE + ["POLICY_YEAR"])
    hist = hist[(hist["NS"] > 1) & (hist["CC"] > 0)].copy()   # one zone alone in its class x type that year says nothing
    hist["Y"] = (hist["ULTIMATE_CLAIMS"] / hist["WRITTEN_PREMIUM"]) / (hist["CC"] / hist["CP"])
    hist["w"] = hist["WRITTEN_PREMIUM"] * hist["SHARE_CLAIMS_COST"].clip(0, 1)

    cls = ult.reset_index().groupby(CRED_COLLECTIVE)[["ULTIMATE_CLAIMS", "WRITTEN_PREMIUM"]].sum()
    cls = (cls["ULTIMATE_CLAIMS"] / cls["WRITTEN_PREMIUM"].replace(0, np.nan)).rename("COMPLEMENT_LR").reset_index()
    out = (lr.rename(columns={"ULTIMATE_LR": "OWN_LR"}).merge(ult["WRITTEN_PREMIUM"].reset_index(), on=SEG, how="left")
             .merge(cls, on=CRED_COLLECTIVE, how="left"))
    res = _hier_credibility(hist)
    if res is None:
        print("Credibility (data): too little history to measure - every segment takes its class x policy type")
        out = out.assign(EST=1.0, Z=0.0, OWN_RELATIVITY=np.nan, ZONE_Z=0.0, ZONE_FACTOR=1.0, SE=np.nan)
        info = {"sigma2": np.nan, "a": np.nan, "b": np.nan, "mu": 1.0}
    else:
        seg, zz, info = res
        out = out.merge(seg[["Z", "Y", "EST"]].rename(columns={"Y": "OWN_RELATIVITY"}).reset_index(), on=SEG, how="left")
        out = out.merge(zz[["ZONE_Z", "ZONE_FACTOR"]].reset_index(), on="ZONE", how="left")
        out["EST"] = out["EST"].fillna(out["ZONE_FACTOR"]).fillna(1.0)      # a segment with no history: its zone's
        out["Z"] = out["Z"].fillna(0.0)
        keys = list(out[SEG].itertuples(index=False, name=None))
        rng, years, boot = np.random.default_rng(0), hist["POLICY_YEAR"].unique(), []
        for _ in range(CRED_BOOTSTRAP):                                      # the years resampled
            hb = pd.concat([hist[hist["POLICY_YEAR"] == y] for y in rng.choice(years, len(years), replace=True)],
                           ignore_index=True)
            r = _hier_credibility(hb)
            if r is not None:
                e = r[0]["EST"]
                boot.append([float(e.get(k, np.nan)) for k in keys])
        out["SE"] = np.nanstd(np.array(boot, dtype=float), axis=0) if boot else np.nan
    # each class x type keeps its own priced-year total
    out["RAW"] = out["COMPLEMENT_LR"] * out["EST"]
    tot = (out.assign(A=out["WRITTEN_PREMIUM"] * out["COMPLEMENT_LR"], B=out["WRITTEN_PREMIUM"] * out["RAW"])
              .groupby(CRED_COLLECTIVE)[["A", "B"]].sum())
    out = out.merge((tot["A"] / tot["B"].replace(0, np.nan)).rename("SCALE").reset_index(), on=CRED_COLLECTIVE, how="left")
    out["ULTIMATE_LR"] = (out["RAW"] * out["SCALE"].fillna(1.0)).fillna(out["OWN_LR"])
    # relative standard error of each segment's priced loss ratio, for decrease_headroom = "data"
    REL_SE.update(zip(out[SEG].astype(str).agg(" | ".join, axis=1), out["SE"] / out["EST"].replace(0, np.nan)))
    # stability: against the last run's estimates
    path = os.path.join(BASE, "fact_segment_credibility.csv")
    prev = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
    if "EST" in prev and "SE" in prev:
        out = out.merge(prev[SEG + ["EST"]].rename(columns={"EST": "PREV_EST"}), on=SEG, how="left")
    else:
        out["PREV_EST"] = np.nan
    out["MOVED"] = (out["EST"] - out["PREV_EST"]).abs() > 2 * out["SE"]
    out.assign(POLICY_YEAR=yr, EPV=info["sigma2"], VHM_SEGMENT=info["a"], VHM_ZONE=info["b"]).to_csv(
        path, index=False, encoding="utf-8")
    zf = out.dropna(subset=["ZONE_FACTOR"]).drop_duplicates("ZONE").set_index("ZONE").sort_index()
    print(f"Credibility (data, {int(hist['POLICY_YEAR'].min())}-{yr}): segments inside a zone "
          + ("differ" if info["a"] and info["a"] > 0 else "do not differ beyond noise") + "; zone factors "
          + ", ".join(f"{z} {r.ZONE_FACTOR:.2f} (weight {r.ZONE_Z:.0%})" for z, r in zf.iterrows())
          + f"; segment weight median {out['Z'].median():.2%}")
    if out["MOVED"].any():
        print(f"WARNING credibility: {int(out['MOVED'].sum())} segment(s) moved more than twice their standard error "
              "since the last run: " + "; ".join(out.loc[out["MOVED"], "ZONE"] + " " + out.loc[out["MOVED"], "CLASS_DESC"]))
    return out[SEG + ["ULTIMATE_LR"]]


def complete_years(df):
    """Policy years whose policies were written across the whole calendar year: effective dates
    inside that year reach both January and December. The latest year of an extract is usually a
    stub (the data stops part-way through it), and future-dated policies can create a later one;
    neither is a fair renewal book."""
    eff = pd.to_datetime(df["POLICY_EFFECTIVE_DATE"], errors="coerce")
    inside = eff.dt.year == df["POLICY_YEAR"]
    months = eff[inside].dt.month.groupby(df.loc[inside, "POLICY_YEAR"]).agg(["min", "max"])
    return sorted(int(y) for y, m in months.iterrows() if m["min"] == 1 and m["max"] == 12)


def load_policies(a, path=None, book=None, experience=True):
    """One book's policies of its priced year. `path` = the pricing-book file (motor's by default); `book`
    selects one book of a file holding several; experience=False skips the motor-only rescaling to its
    reserving (the other lines' book is already on their developed experience)."""
    df = pd.read_csv(path or os.path.join(BASE, "fact_policy_pricing.csv"), low_memory=False)
    if book is not None and "BOOK" in df:
        df = df[df["BOOK"] == book].copy()
    years = sorted(df["POLICY_YEAR"].dropna().unique().astype(int))
    complete = complete_years(df) if "POLICY_EFFECTIVE_DATE" in df else []
    cy = current_year()[1]
    if a["policy_year"]:
        yr = a["policy_year"]
    elif months_known() < 12 and cy not in complete and "POLICY_EFFECTIVE_DATE" in df:
        # P1-12: a part year. Next year's renewals are this year's policies, half not yet written, so the book is
        # the 12 months written to the as-of date (part of last year and this year so far), labelled this year.
        as_of = report_as_of()
        eff = pd.to_datetime(df["POLICY_EFFECTIVE_DATE"], errors="coerce")
        df = df[(eff > as_of - pd.DateOffset(years=1)) & (eff <= as_of)].copy()
        print(f"Policy years in file: {years[0]}-{years[-1]}; current year {cy} has {months_known()} months -> "
              f"book = policies written {(as_of - pd.DateOffset(years=1)).date()} to {as_of.date()} "
              f"(policy years {sorted(df['POLICY_YEAR'].unique().astype(int))}), priced for {cy + 1}")
        yr = cy
        return _prepare_book(df, a, book, experience), yr
    elif complete:
        yr = complete[-1]
    else:
        yr = years[-1]
        print("WARNING: no policy year written across a full calendar year; using the latest year")
    print(f"Policy years in file: {years[0]}-{years[-1]}, complete: "
          f"{', '.join(map(str, complete)) or 'none'}  -> using {yr}")
    df = df[df["POLICY_YEAR"] == yr].copy()
    return _prepare_book(df, a, book, experience), yr


def _prepare_book(df, a, book, experience):
    n_raw = len(df)
    # drop cancellations / negative premium / zero exposure (same logic as 'Total Charged Premium')
    df = df[(df["charged_premium"] > 0) & (df["EXPOSURE_YEARS"] > 0)].copy()
    df = df.dropna(subset=["expected_frequency_per_year", "expected_severity"])
    print(f"Rows kept after cleaning: {len(df):,} of {n_raw:,}")

    df["base_premium"] = df["charged_premium"]
    df["commission_rate"] = (df["COMMISSION"] / df["TOTAL_PREMIUM"]).clip(0, 0.5).fillna(0)
    df["admin_per_policy"] = a["admin_rate_of_baseline_premium"] * df["base_premium"]  # fixed per policy
    if experience:
        df = apply_expected_claims(df)
    # model claims: exposure x frequency x severity (+ external shocks)
    df["claims_if_retained"] = (df["EXPOSURE_YEARS"] * df["expected_frequency_per_year"]
                                * (1 + a["ext_freq_trend"])
                                * df["expected_severity"] * (1 + a["ext_severity_inflation"]))
    # D. technical premium = expected claims / (1 - commission - admin - margin)
    load = (1 - commission_expense(df["commission_rate"]) - a["admin_rate_of_baseline_premium"]
            - a["target_margin"]).clip(lower=0.30)
    df["technical_premium"] = df["claims_if_retained"] / load
    # risk percentile inside segment (0 = lowest risk, 1 = highest) from pure premium
    # mid-rank percentile, (rank - 0.5) / n: averages exactly 0.5 in every segment, so the risk_gamma tilt averages out;
    # 2026-12-15 fix: rank(pct=True) gave a one-policy segment 1.0 ("highest risk"), halving its price reaction
    grp = df.groupby(SEG)["pure_premium_per_year"]
    df["risk_pct"] = (grp.rank(method="average") - 0.5) / grp.transform("size")
    df["p0"] = renewal_rates(df, a, a.get("renewal_path"), book)
    return df


def load_new_business(path=None, book=None):
    """E4: next year's new business per segment from the forecast (step 07, fact_new_business.csv; other
    lines: step 24, fact_line_new_business.csv). Empty when there is none: the no-change book is then the
    renewals only, as before."""
    path = path or os.path.join(BASE, "fact_new_business.csv")
    if not os.path.exists(path):
        print(f"New business: no {os.path.basename(path)} - the no-change book is renewals only")
        return {}
    nb = pd.read_csv(path)
    if book is not None and "BOOK" in nb:
        nb = nb[nb["BOOK"] == book]
    print(f"New business: {nb['NB_PREMIUM'].sum():,.0f} next 12 months over {len(nb)} segments (step 07), "
          "in the no-change book with the renewals")
    return {tuple(r[c] for c in SEG): float(r["NB_PREMIUM"]) for _, r in nb.iterrows()}


def nb_average_premium(df, experience):
    """P1-26 gap 4: each segment's average premium per new-business policy, from the priced book's own new policies
    (renewal_link.py: no car of the policy continues the same owner's cover). Other lines and segments with no new
    policy fall back to the segment's average premium per policy."""
    seg_avg = df.groupby(SEG)["base_premium"].transform("mean")
    df["nb_avg_premium"] = seg_avg
    path = os.path.join(BASE, "fact_vehicle.parquet")
    if not experience or not os.path.exists(path):
        return df
    v = pd.read_parquet(path, columns=["VEHICLE_ID", "POLICY_NO", "POLICY_YEAR", "COVER_START", "COVER_END",
                                       "GROSS_PREMIUM", "DRIVER_AGE"])
    v = v[v["POLICY_YEAR"].isin(df["POLICY_YEAR"].unique()) | v["POLICY_YEAR"].isin(df["POLICY_YEAR"].unique() - 1)]
    flags = policy_renewals(v)[["POLICY_NO", "POLICY_YEAR", "IS_RENEWAL"]]
    flags = flags.astype({"POLICY_NO": str, "POLICY_YEAR": "int64"})
    m = df[["POLICY_NO", "POLICY_YEAR"]].astype({"POLICY_NO": str, "POLICY_YEAR": "int64"}).merge(flags, on=["POLICY_NO", "POLICY_YEAR"], how="left")
    is_new = (m["IS_RENEWAL"].fillna(0) == 0).to_numpy()
    nb = df.loc[is_new].groupby(SEG)["base_premium"].mean().rename("NB_AVG").reset_index()
    df["nb_avg_premium"] = df[SEG].merge(nb, on=SEG, how="left")["NB_AVG"].fillna(seg_avg.reset_index(drop=True)).to_numpy()
    n_new, n = int(is_new.sum()), len(df)
    print(f"New business: {n_new:,} of {n:,} priced policies are new ({n_new / n:.1%}), average premium "
          f"{df.loc[is_new, 'base_premium'].mean():,.0f} against {df.loc[~is_new, 'base_premium'].mean():,.0f} for renewals")
    return df


def align_renewals(df, a, path=None):
    """P1-10: scale each segment's renewing book (premium, claims, expenses, policies; not the renewal rate, which still
    sets how customers react to price) so its no-change renewal premium equals step 07's forecast for that segment.
    ren_scale = 1 when the basis is "measured", the file is missing, or a segment has no forecast row."""
    df["ren_scale"] = 1.0
    path = path or os.path.join(BASE, "fact_renewal_forecast.csv")
    a["renewal_alignment"] = pd.DataFrame()
    if a["renewal_premium_basis"] != "forecast":
        return df
    if not os.path.exists(path):
        print(f"Renewals: no {os.path.basename(path)} - no-change renewals stay book x measured rate")
        return df
    fc = pd.read_csv(path).set_index(SEG)["RENEWAL_PREMIUM"]
    measured = (df["base_premium"] * df["p0"]).groupby([df[c] for c in SEG]).sum()
    scale = (fc.reindex(measured.index) / measured.replace(0, np.nan)).fillna(1.0)
    df["ren_scale"] = df[SEG].merge(scale.rename("S").reset_index(), on=SEG, how="left")["S"].fillna(1.0).to_numpy()
    a["renewal_alignment"] = pd.DataFrame({"MEASURED_RENEWAL_PREMIUM": measured,
                                           "FORECAST_RENEWAL_PREMIUM": fc.reindex(measured.index),
                                           "SCALE": scale}).reset_index()
    print(f"Renewals: no-change renewing premium {measured.sum():,.0f} (book x measured rate) -> "
          f"{(df['base_premium'] * df['p0'] * df['ren_scale']).sum():,.0f} (Forecast page, step 07); "
          f"forecast for segments not in the book: {fc.drop(measured.index, errors='ignore').sum():,.0f}")
    return df


FORECAST_FILES = {True: "fact_forecast_motor_class.csv", False: "fact_line_forecast.csv"}   # motor / other lines


def forecast_class_totals(experience, path=None):
    """6b: the Forecast page's next 12 months per class (motor: step 07's class rows; other lines: step 22), premium
    and claims as page 1 shows them: large claims replaced by their spread (Power BI's CLAIMS_EX_LARGE)."""
    path = path or os.path.join(BASE, FORECAST_FILES[experience])
    if not os.path.exists(path):
        return pd.DataFrame(columns=["PREMIUM", "CLAIMS"])
    fc = pd.read_csv(path)
    fc = fc[(fc["PERIOD_TYPE"] == "forecast") & (fc["FORECAST_HORIZON"] == "12M")]
    claims = (fc["FORECAST_CLAIMS"].fillna(0.0) - fc.get("CLAIMS_LARGE", 0.0).fillna(0.0)
              + fc.get("LARGE_SPREAD", 0.0).fillna(0.0))
    return pd.DataFrame({"PREMIUM": fc["FORECAST_PREMIUM"].fillna(0.0), "CLAIMS": claims}).groupby(fc["SEGMENT_ID"]).sum()


def align_to_forecast(df, a, book, experience, path=None):
    """6b (2026-12-09): with [optimizer] nochange_basis = "forecast", each class's no-change book (renewals + new
    business at 0%) equals the Forecast page's next 12 months, premium and claims, so Optimal price, What-If and Safe
    Zone start from page 1's totals.
    Premium: the class's new business becomes the forecast premium less its renewals, shared between its segments as
    before (by their new business, else their renewals), so renewals keep the Forecast page's figure (P1-10). Only if
    the renewals alone are above the forecast is the renewing book scaled down too (REN_FACTOR < 1, new business 0).
    Claims: one factor per class on every policy's expected claims (and technical price), so the claims level is the
    forecast's while the model still shares it between segments and policies.
    A class without a forecast row, or with no forecast premium, keeps its book. Returns df; the record per class is
    a["forecast_alignment"]."""
    a["forecast_alignment"] = pd.DataFrame()
    if a["nochange_basis"] != "forecast":
        return df
    fc = forecast_class_totals(experience, path)
    if fc.empty:
        print(f"[{book}] No-change book: no {FORECAST_FILES[experience]} - keeps the pricing book's totals")
        return df
    w = df["ren_scale"] if "ren_scale" in df else pd.Series(1.0, index=df.index)
    keys = [df[c] for c in SEG]
    seg = pd.DataFrame({"REN_PREMIUM": (df["base_premium"] * df["p0"] * w).groupby(keys).sum(),
                        "REN_CLAIMS": (df["claims_if_retained"] * df["p0"] * w).groupby(keys).sum()})
    seg["NB"] = [a["new_business"].get(k, 0.0) for k in seg.index]
    seg["NB_CLAIMS"] = seg["NB"] * seg["REN_CLAIMS"] / seg["REN_PREMIUM"].where(seg["REN_PREMIUM"] > 0)
    seg["NB_CLAIMS"] = seg["NB_CLAIMS"].fillna(0.0)
    rows, nb_new, ren_f, claims_f = [], {}, {}, {}
    for cls, s in seg.groupby(level="CLASS_DESC"):
        prem0, claims0 = s["REN_PREMIUM"].sum() + s["NB"].sum(), s["REN_CLAIMS"].sum() + s["NB_CLAIMS"].sum()
        tp = float(fc["PREMIUM"].get(cls, np.nan))
        tc = float(fc["CLAIMS"].get(cls, np.nan))
        row = {"BOOK": book, "CLASS_DESC": cls, "BOOK_PREMIUM": prem0, "BOOK_CLAIMS": claims0,
               "FORECAST_PREMIUM": tp, "FORECAST_CLAIMS": tc, "RENEWAL_PREMIUM": s["REN_PREMIUM"].sum(),
               "NB_BEFORE": s["NB"].sum(), "NB_AFTER": s["NB"].sum(), "REN_FACTOR": 1.0, "CLAIMS_FACTOR": 1.0,
               "PREMIUM_AFTER": prem0, "CLAIMS_AFTER": claims0, "STATUS": "kept: no forecast premium"}
        if not (tp > 0) or s["REN_PREMIUM"].sum() <= 0:
            rows.append(row)
            continue
        ren = s["REN_PREMIUM"].sum()
        nb_total = tp - ren
        if nb_total >= 0:
            share = s["NB"] if s["NB"].sum() > 0 else s["REN_PREMIUM"]
            nb = share / share.sum() * nb_total
            rf = 1.0
        else:                       # the renewals alone are above the forecast: no new business, renewals scaled down
            nb, rf = s["NB"] * 0.0, tp / ren
        nb_claims = nb * s["REN_CLAIMS"] / s["REN_PREMIUM"].where(s["REN_PREMIUM"] > 0)
        claims1 = (s["REN_CLAIMS"] * rf).sum() + (nb_claims.fillna(0.0) * rf).sum()
        cf = tc / claims1 if (tc == tc and claims1 > 0) else 1.0
        nb_new.update(nb.to_dict())
        ren_f[cls], claims_f[cls] = rf, cf
        row.update(NB_AFTER=float(nb.sum()), REN_FACTOR=rf, CLAIMS_FACTOR=cf, PREMIUM_AFTER=tp, CLAIMS_AFTER=claims1 * cf,
                   STATUS="aligned" if tc == tc else "premium aligned; no forecast claims")
        rows.append(row)
    a["new_business"] = {**a["new_business"], **nb_new}
    rf = df["CLASS_DESC"].map(ren_f).fillna(1.0)
    cf = df["CLASS_DESC"].map(claims_f).fillna(1.0)
    df["ren_scale"] = w * rf
    for c in ("claims_if_retained", "technical_premium", "expected_severity", "pure_premium_per_year"):
        df[c] = df[c] * cf
    rec = pd.DataFrame(rows)
    a["forecast_alignment"] = rec
    print(f"[{book}] No-change book to the Forecast page (12M): premium {rec['BOOK_PREMIUM'].sum():,.0f} -> "
          f"{rec['PREMIUM_AFTER'].sum():,.0f}, claims {rec['BOOK_CLAIMS'].sum():,.0f} -> {rec['CLAIMS_AFTER'].sum():,.0f}; "
          + ", ".join(f"{r.CLASS_DESC} claims x{r.CLAIMS_FACTOR:.3f}" + (f", renewals x{r.REN_FACTOR:.3f}" if r.REN_FACTOR != 1 else "")
                      for r in rec.itertuples()))
    return df


def renewal_rates(df, a, path=None, book=None):
    """E1: chance each policy renews at an unchanged price = its segment's measured renewal rate
    (step 17; other lines step 24); the company's measured rate (company_renewal_rate) when the rates are missing."""
    path = path or os.path.join(BASE, "fact_renewal_rates.csv")
    rates = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
    if book is not None and "BOOK" in rates:
        rates = rates[rates["BOOK"] == book]
    if rates.empty:
        print(f"Renewal: no {os.path.basename(path)} rates for this book - using the company's measured rate "
              f"{a['baseline_renewal']:.2%} for every segment (other books' renewals)")
        a["renewal_source"] = "company measured rate (other books)"
        return pd.Series(a["baseline_renewal"], index=df.index)
    a["renewal_source"] = f"measured ({os.path.basename(path)})"
    p0 = df[SEG].merge(rates[SEG + ["RENEWAL_RATE"]], on=SEG, how="left")["RENEWAL_RATE"]
    p0 = p0.fillna(float(rates["PORTFOLIO_RATE"].iloc[0])).to_numpy()
    w = df["EXPOSURE_YEARS"].to_numpy()
    print(f"Renewal: measured per segment ({os.path.basename(path)}), exposure-weighted {np.average(p0, weights=w):.1%}, "
          f"range {p0.min():.1%} to {p0.max():.1%}")
    return pd.Series(p0, index=df.index)


# ------------------------------------------------------------------ RETENTION
def logit(p):
    return np.log(p / (1 - p))


REACTION_PRICE_STEP = 0.10   # method constant: a sensitivity is the share of renewers lost when the price rises 10%


def effective_k(s, p0, a=None):
    """2026-12-14: the logit slope (per +100% price) at which a price 10% higher keeps (1 - s%) of the customers who
    would renew at no change, for a renewal rate p0. s = the company's SENSITIVITY_LOW / BASE / HIGH (DSS_CONFIG), a
    business number; replaces k rescaled from an assumed 90% reference renewal."""
    p1 = p0 * (1 - s / 100.0)
    return (logit(p0) - logit(p1)) / REACTION_PRICE_STEP


def retention_prob(pc, k, risk_pct, a, p0):
    """P(renewal_i) = 1/(1+exp(-Z)); Z = logit(P0_i) - k_i * pc"""
    k_i = effective_k(k, p0, a) * (1 + a["risk_gamma"] * (0.5 - risk_pct) * 2)   # avg ~ k
    z = logit(p0) - k_i * pc
    return 1 / (1 + np.exp(-z))


def implied_arc_elasticity(k, a, p0, pc=0.10):
    """Sanity check: % change in retention / % change in price."""
    p1 = 1 / (1 + np.exp(-(logit(p0) - effective_k(k, p0, a) * pc)))
    return ((p1 - p0) / p0) / pc


# ------------------------------------------------------------------ SCENARIOS
def evaluate(g, pc, k, a, nb0=0.0):
    p = retention_prob(pc, k, g["risk_pct"].values, a, g["p0"].values)
    p0 = g["p0"].values
    expo = g["EXPOSURE_YEARS"].values
    retained_expo = expo * p
    base = g["base_premium"].values
    # P1-10: the renewing book's size on the Forecast page's renewals (align_renewals); the rate p is unchanged
    w = g["ren_scale"].values if "ren_scale" in g else np.ones(len(g))
    ren_premium = (base * (1 + pc) * p * w).sum()
    ren_claims = (g["claims_if_retained"].values * p * w).sum()
    ren_commission = (base * (1 + pc) * p * w * g["commission_rate"].values).sum()
    ren_admin = (g["admin_per_policy"].values * p * w).sum()          # per retained policy
    # E4: next year's new business for these segments (step 07), at the same relative volume reaction as the
    # renewers (no quote data: an assumption, the sensitivity cases give the range), with the renewers'
    # no-change claims and expense rates per riyal
    prem0 = (base * p0 * w).sum()
    volume = (expo * p).sum() / max((expo * p0).sum(), 1e-9)
    volume = 1 + a.get("nb_price_reaction", 1.0) * (volume - 1)     # P1-26 gap 3: new business's own reaction
    nb_premium = nb0 * (1 + pc) * volume
    nb_claims = nb0 * volume * (g["claims_if_retained"].values * p0 * w).sum() / max(prem0, 1e-9)
    nb_commission = nb_premium * (base * p0 * w * g["commission_rate"].values).sum() / max(prem0, 1e-9)
    nb_admin = nb0 * volume * a["admin_rate_of_baseline_premium"]
    premium, claims = ren_premium + nb_premium, ren_claims + nb_claims
    commission, admin = ren_commission + nb_commission, ren_admin + nb_admin
    commission = commission_expense(commission)     # P1-25: the commission deducted; 0 when the premium is after commission
    expenses = commission + admin
    profit = premium - claims - expenses
    ret_expo_total = retained_expo.sum()
    return {
        "premium_change": pc,
        "scenario_premium": premium,
        "retention": ret_expo_total / expo.sum(),             # exposure-weighted
        "retained_policy_count": (p * w).sum(),
        "retained_exposure": ret_expo_total,
        "original_exposure": expo.sum(),
        # risk mix: exposure-weighted pure premium of retained book
        "risk_mix": (retained_expo * g["pure_premium_per_year"].values).sum() / ret_expo_total,
        "frequency": (retained_expo * g["expected_frequency_per_year"].values).sum() / ret_expo_total,
        "severity": (p * g["claims_if_retained"].values).sum()
                    / max((p * expo * g["expected_frequency_per_year"].values).sum(), 1e-9),
        "expected_claims": claims,
        "expected_commission": commission,
        "expected_admin_expense": admin,
        "expected_total_expenses": expenses,
        "loss_ratio": claims / premium if premium > 0 else np.nan,
        "expense_ratio": expenses / premium if premium > 0 else np.nan,
        "combined_ratio": (claims + expenses) / premium if premium > 0 else np.nan,
        "underwriting_profit": profit,
        # E4 parts, after the original columns (written last: Power BI reads these files by position)
        "renewal_premium": ren_premium, "renewal_claims": ren_claims, "renewal_expenses": commission_expense(ren_commission) + ren_admin,
        "nb_premium": nb_premium, "nb_claims": nb_claims, "nb_expenses": commission_expense(nb_commission) + nb_admin,
        # P1-26: policies in force = distinct policies of the segment's priced book (the base of Policies kept)
        "book_policy_count": g["POLICY_NO"].nunique() if "POLICY_NO" in g else len(g),
        # P1-26 gap 4: next year's new-business policies = its premium at today's price / the segment's new policies'
        # average premium (nb_average_premium)
        "nb_policy_count": nb_premium / (1 + pc) / g["nb_avg_premium"].iloc[0] if "nb_avg_premium" in g and g["nb_avg_premium"].iloc[0] > 0 else np.nan,
    }


def new_business_for(g, a):
    """E4: next year's new business of the segments in this group (step 07's fact_new_business.csv)."""
    keys = g[SEG].drop_duplicates().itertuples(index=False, name=None)
    return float(sum(a["new_business"].get(tuple(k), 0.0) for k in keys))


def run_segment(g, seg_key, case, k, a):
    nb0 = new_business_for(g, a)
    rows = [evaluate(g, pc, k, a, nb0) for pc in a["premium_grid"]]
    res = pd.DataFrame(rows)
    base = res.loc[np.isclose(res["premium_change"], 0.0)].iloc[0]   # 0%-change, same retention basis
    tech_change = g["technical_premium"].sum() / g["base_premium"].sum() - 1
    tech_cap = max(tech_change, 0.0) + tech_tolerance(" | ".join(seg_key), tech_change, a)

    res["profit_change"] = res["underwriting_profit"] - base["underwriting_profit"]
    res["exposure_change_vs_base"] = res["retained_exposure"] / base["retained_exposure"] - 1
    # E4: share of the customers who would renew at no change that are still kept at this price
    vs_nochange = res["retained_exposure"] / base["retained_exposure"]
    floor_measure = vs_nochange if a["floor_basis"] == "relative" else res["retention"]
    # each rule kept separately so we can say which one binds
    res["pass_retention"] = floor_measure >= a["retention_floor"]
    res["pass_range"] = res["premium_change"].between(a["premium_change_min"], a["premium_change_max"])
    res["pass_technical"] = res["premium_change"] <= tech_cap + 1e-9
    res["pass_profit"] = res["profit_change"] >= a["min_profit_improvement"]
    res["is_feasible"] = (res["pass_retention"] & res["pass_range"]
                          & res["pass_technical"] & res["pass_profit"])
    if a["selection_rule"] == "reach_target":   # the price aims at the target: only retention and range bind
        res["is_feasible"] = res["pass_retention"] & res["pass_range"]
    res["technical_change"] = tech_change
    for col, v in zip(SEG, seg_key):
        res[col] = v
    res["segment_id"] = " | ".join(seg_key)
    res["sensitivity_case"] = case
    res["retention_floor"] = a["retention_floor"]
    # no-change baseline carried on every row (used by Power BI and 10_underwriting_pnl)
    res["nochange_premium"] = base["scenario_premium"]
    res["nochange_claims"] = base["expected_claims"]
    res["nochange_expenses"] = base["expected_total_expenses"]
    res["nochange_profit"] = base["underwriting_profit"]
    res["nochange_combined_ratio"] = base["combined_ratio"]
    res["nochange_retained_exposure"] = base["retained_exposure"]
    res["retention_vs_nochange"] = vs_nochange     # moved to the end of the file when it is written (main)
    # E4: the two parts of the no-change book, so reports and the gate can show them apart
    for part in ("renewal_premium", "renewal_claims", "renewal_expenses", "nb_premium", "nb_claims", "nb_expenses"):
        res[f"nochange_{part}"] = base[part]
    return res


def binding_reason(res, r):
    """B. Why did the engine not go one step higher?"""
    nxt = res[res["premium_change"] > r["premium_change"] + 1e-9].head(1)
    if nxt.empty:
        return "grid maximum"
    n = nxt.iloc[0]
    if not n["pass_range"]:
        return "price cap"
    if not n["pass_technical"]:
        return "technical price"
    if not n["pass_retention"]:
        return "retention floor"
    return "profit peak"          # next step is allowed but earns less


def pick_reach_target(res):
    """H. Smallest increase that reaches the target inside the retention floor; none when already under
    target; the highest the floor allows when it cannot be reached."""
    target = ASSUMPTIONS["target_combined_ratio"]
    feas = res[res["is_feasible"] & (res["premium_change"] > -1e-9)]
    if feas.empty:
        r = res.loc[np.isclose(res["premium_change"], 0.0)].iloc[0].copy()
        r["selection_note"] = "NO FEASIBLE SCENARIO - holding current price"
        r["binding_constraint"] = "none feasible"
        return r
    reach = feas[feas["combined_ratio"] <= target]
    if not reach.empty:
        r = reach.iloc[reach["premium_change"].argmin()].copy()
        held = np.isclose(r["premium_change"], 0.0)
        grow = pick_grow(res) if held else None
        if grow is not None:
            return grow
        r["selection_note"] = "under target - no increase needed" if held else "smallest increase reaching target"
        r["binding_constraint"] = "under target" if held else "reaches target"
        return r
    r = feas.iloc[feas["premium_change"].argmax()].copy()
    r["selection_note"] = "target out of reach - highest allowed"
    r["binding_constraint"] = "price cap" if np.isclose(r["premium_change"], ASSUMPTIONS["premium_change_max"]) else "retention floor"
    return r


def headroom(res, a, base=None):
    """How far under target a segment must be at no change to take a decrease. A number: that many points for every
    segment. "data": twice the segment's own standard error, in combined-ratio points (its loss ratio at no change x
    the relative standard error of its priced loss ratio: motor's from credibility_blend, the other books' from their
    class's in step 21's fact_line_pricing.csv); a segment whose error is not measured (a parent group, a class with
    one usable year) cannot show it is under target beyond chance, so it takes no decrease."""
    h = a["decrease_headroom"]
    if h != "data":
        return h
    base = base if base is not None else res.loc[np.isclose(res["premium_change"], 0.0)].iloc[0]
    v = 2 * rel_se(str(res["segment_id"].iloc[0])) * base["loss_ratio"]
    return v if np.isfinite(v) else np.inf


def rel_se(sid: str) -> float:
    """Relative standard error of a segment's priced loss ratio (so of its technical price): motor's from
    credibility_blend, the other books' from their class's in step 21's fact_line_pricing.csv; nan when not measured."""
    rel = REL_SE.get(sid, np.nan)
    if not np.isfinite(rel):
        if "_lines" not in REL_SE:
            path = os.path.join(BASE, "fact_line_pricing.csv")
            lp = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame(columns=["CLASS_DESC"])
            REL_SE["_lines"] = ((lp["CREDIBLE_LR_SE"] / lp["CREDIBLE_LR"].replace(0, np.nan)).groupby(lp["CLASS_DESC"]).first()
                                if "CREDIBLE_LR_SE" in lp else pd.Series(dtype=float))
        parts = sid.split(" | ")
        rel = REL_SE["_lines"].get(parts[1], np.nan) if len(parts) == 3 else np.nan
    return float(rel)


def tech_tolerance(seg_id: str, tech_change: float, a) -> float:
    """How far above the technical change a price may go. A number: that many points for every segment. "data"
    (2026-12-20): twice the segment's own standard error of its technical price, in points of premium change
    ((1 + technical change) x its relative standard error), the same measure as the decrease allowance; a segment
    whose error is not measured gets none (it cannot show the technical price may be higher than estimated)."""
    t = a["tech_tolerance"]
    if t != "data":
        return t
    v = 2 * rel_se(seg_id) * (1 + tech_change)
    return v if np.isfinite(v) else 0.0


def grow_ok(res, pc, a=None):
    """P1-9: may this segment take decrease `pc`? It must be well under target at no change (decrease_headroom),
    stay under target at the new price, keep the retention floors, and earn more than at no change."""
    a = a or ASSUMPTIONS
    if not a["allow_decreases"] or pc > -1e-9:
        return False
    base = res.loc[np.isclose(res["premium_change"], 0.0)].iloc[0]
    if not base["combined_ratio"] <= a["target_combined_ratio"] - headroom(res, a, base) + 1e-12:
        return False
    r = res.loc[np.isclose(res["premium_change"], pc)].iloc[0]
    return bool(r["is_feasible"] and r["combined_ratio"] <= a["target_combined_ratio"]
                and r["profit_change"] > max(a["min_profit_improvement"], 0.0))


def pick_grow(res):
    """P1-9 Grow: of the decreases grow_ok allows, the one with the most profit; None when there is none."""
    ok = [pc for pc in res.loc[res["premium_change"] < -1e-9, "premium_change"] if grow_ok(res, pc)]
    if not ok:
        return None
    cand = res[res["premium_change"].isin(ok)]
    r = cand.loc[cand["underwriting_profit"].idxmax()].copy()
    r["selection_note"] = "well under target - decrease brings customers and profit"
    r["binding_constraint"] = "grow"
    return r


def pick_optimal(res):
    if ASSUMPTIONS["selection_rule"] == "reach_target":
        return pick_reach_target(res)
    feas = res[res["is_feasible"]]
    if feas.empty:                      # nothing passes -> fall back to 0% and say so
        r = res.loc[np.isclose(res["premium_change"], 0.0)].iloc[0].copy()
        r["selection_note"] = "NO FEASIBLE SCENARIO - holding current price"
        r["binding_constraint"] = "none feasible"
        return r
    r = feas.loc[feas["underwriting_profit"].idxmax()].copy()
    r["selection_note"] = "highest-profit feasible"
    r["binding_constraint"] = binding_reason(res, r)
    return r


def port_retention(o, a=None):
    """Portfolio retention as the floor reads it: share of the book kept, or (E4, floor_basis
    "relative") share of the no-change renewers kept."""
    if (a or ASSUMPTIONS)["floor_basis"] == "relative":
        return o["retained_exposure"].sum() / o["nochange_retained_exposure"].sum()
    return o["retained_exposure"].sum() / o["original_exposure"].sum()


def portfolio_repair(opt, results, a, floor=None):
    """Portfolio retention floor couples segments. Prototype repair: while the portfolio
    is below the floor, step the segment with the lowest profit-lost-per-exposure-regained
    down one grid step (only to steps that are feasible)."""
    floor = a["portfolio_retention_floor"] if floor is None else floor
    opt = opt.copy()
    grid = np.array(sorted(a["premium_grid"]))

    guard = 0
    while port_retention(opt) < floor and guard < 5000:
        guard += 1
        best, best_cost, best_row = None, np.inf, None
        for i, r in opt.iterrows():
            idx = int(np.argmin(np.abs(grid - r["premium_change"])))
            # The portfolio floor may hold an increase back, never create a discount: a segment at or
            # under no change keeps its price (2026-11-12: it cut two small profitable segments to -10%,
            # giving up 15.6K of profit for a dozen policies, to make up for increases elsewhere)
            if idx == 0 or grid[idx - 1] < -1e-9:
                continue
            cand = results[(results["segment_id"] == r["segment_id"]) &
                           (results["sensitivity_case"] == r["sensitivity_case"]) &
                           np.isclose(results["premium_change"], grid[idx - 1]) &
                           results["is_feasible"]]
            if cand.empty:
                continue
            c = cand.iloc[0]
            d_ret = c["retained_exposure"] - r["retained_exposure"]
            d_profit = r["underwriting_profit"] - c["underwriting_profit"]
            if d_ret > 0 and d_profit / d_ret < best_cost:
                best, best_cost, best_row = i, d_profit / d_ret, c
        if best is None:
            break
        cols = best_row.index.intersection(opt.columns)
        opt.loc[best, cols] = best_row[cols]
        opt.at[best, "selection_note"] = "stepped down for portfolio retention floor"
        opt.at[best, "binding_constraint"] = "portfolio retention floor"
    opt["portfolio_floor_breached"] = port_retention(opt) < floor
    return opt


# ------------------------------------------------------------------ CREDIBILITY FALLBACK
def parent_levels(seg_key):
    """E. Where a small segment borrows its decision from, most specific first."""
    zone, cls, _ = seg_key
    return [("zone x class", {"ZONE": zone, "CLASS_DESC": cls}),
            ("class", {"CLASS_DESC": cls})]


def choose_all_segments(df, case, k, a, parent_cache):
    """Run every segment on its own policies. Credible segments choose their own price;
    small segments take the price chosen for their nearest credible parent group and
    keep their own premium, claims and retention at that price."""
    results, picks = [], []
    for key, g in df.groupby(SEG):
        res = run_segment(g, key, case, k, a)
        results.append(res)
        if len(g) >= a["min_segment_policies"]:
            r = pick_optimal(res)
            r["credibility_level"] = "segment"
            r["decision_source"] = r["segment_id"]
            picks.append(r)
            continue
        r = None
        for level, filt in parent_levels(key):
            mask = np.logical_and.reduce([df[c] == v for c, v in filt.items()])
            parent = df[mask]
            if len(parent) < a["min_segment_policies"]:
                continue
            pkey = (case, level, tuple(filt.values()))
            if pkey not in parent_cache:
                pid = tuple(filt.get(c, "ALL") for c in SEG)
                parent_cache[pkey] = pick_optimal(run_segment(parent, pid, case, k, a))
            p = parent_cache[pkey]
            if p["premium_change"] < -1e-9 and a["selection_rule"] == "reach_target" and not grow_ok(res, p["premium_change"], a):
                # P1-9: a group's decrease passes on only to a small segment that would earn it on its own figures
                r = res.loc[np.isclose(res["premium_change"], 0.0)].iloc[0].copy()
                r["selection_note"] = f"{level} takes a decrease this segment does not earn - holding current price"
                r["binding_constraint"] = "under target" if r["combined_ratio"] <= a["target_combined_ratio"] else "none feasible"
                r["credibility_level"] = level
                r["decision_source"] = p["segment_id"]
                break
            r = res.loc[np.isclose(res["premium_change"], p["premium_change"])].iloc[0].copy()
            r["selection_note"] = f"borrowed from {level} ({len(parent)} policies)"
            r["binding_constraint"] = p["binding_constraint"]
            r["credibility_level"] = level
            r["decision_source"] = p["segment_id"]
            break
        if r is None:                       # no credible parent at all
            r = res.loc[np.isclose(res["premium_change"], 0.0)].iloc[0].copy()
            r["selection_note"] = "not credible - holding current price"
            r["binding_constraint"] = "not credible"
            r["credibility_level"] = "none"
            r["decision_source"] = ""
        picks.append(r)
    return pd.concat(results, ignore_index=True), pd.DataFrame(picks).reset_index(drop=True)


def floor_sensitivity(picks, results, case, a):
    """F. What the portfolio looks like under different portfolio retention floors."""
    rows = []
    for fl in a["floor_sensitivity"]:
        o = portfolio_repair(picks, results, a, floor=fl)
        prem = o["scenario_premium"].sum()
        rows.append({
            "sensitivity_case": case,
            "portfolio_retention_floor": fl,
            "portfolio_retention": port_retention(o),
            "expected_premium": prem,
            "expected_profit": o["underwriting_profit"].sum(),
            "profit_change": o["profit_change"].sum(),
            "combined_ratio": (o["expected_claims"].sum() + o["expected_total_expenses"].sum()) / prem,
            "median_premium_change": o["premium_change"].median(),
            "segments_stepped_down": int((o["selection_note"]
                                          == "stepped down for portfolio retention floor").sum()),
            "floor_breached": bool(o["portfolio_floor_breached"].any()),
            "is_selected_floor": np.isclose(fl, a["portfolio_retention_floor"]),
        })
    return rows


# ------------------------------------------------------------------ DECREASE CHECK (P1-9)
DECREASE_K_SEARCH = 99.9    # method constant: the strongest price reaction searched (% of renewers lost at +10%)


def _floor_ok(row, base, a):
    measure = row["retained_exposure"] / base["retained_exposure"] if a["floor_basis"] == "relative" else row["retention"]
    return measure >= a["retention_floor"]


def _smallest_k(test, hi=DECREASE_K_SEARCH, tol=0.05):
    """Smallest price reaction (% of renewers lost at +10%) for which test holds (it gets easier as the reaction
    grows); inf when even `hi` fails."""
    if not test(hi):
        return np.inf
    lo = 0.0
    while hi - lo > tol:
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if test(mid) else (mid, hi)
    return hi


def decrease_check_segment(g, a, nb0, sid=""):
    """P1-9: for one credible segment, how strongly would customers have to react to price for a decrease to pay?
    grow: the smallest k at which some allowed decrease earns more than no change and stays under target (only for
    a segment well under target). target: for a segment over target, the smallest k at which a decrease brings it to
    target (only possible if the customers it brings are cheaper risks). Also the figures at the deepest decrease:
    extra customers needed vs given, and the fall in claims per riyal needed vs given by the strongest case."""
    t, cuts = a["target_combined_ratio"], [pc for pc in a["premium_grid"] if pc < -1e-9]
    k_strong = max(a["sensitivity_cases"].values())
    base = evaluate(g, 0.0, k_strong, a, nb0)          # no change: the same at any k
    cr0, profit0, p0 = base["combined_ratio"], base["underwriting_profit"], base["scenario_premium"]
    c0, comm0, adm0 = base["expected_claims"], base["expected_commission"], base["expected_admin_expense"]
    deep = min(cuts) if cuts else np.nan
    out = {"nochange_combined_ratio": cr0, "nochange_profit": profit0, "deepest_decrease": deep,
           "eligible_grow": bool(cuts) and cr0 <= t - headroom(pd.DataFrame({"segment_id": [sid]}), a, base) + 1e-12,
           "over_target": cr0 > t}

    def grow_at(k):
        return any(r["combined_ratio"] <= t and r["underwriting_profit"] - profit0 > max(a["min_profit_improvement"], 0.0)
                   and _floor_ok(r, base, a) for r in (evaluate(g, pc, k, a, nb0) for pc in cuts))

    def target_at(k):
        return any(r["combined_ratio"] <= t and _floor_ok(r, base, a) for r in (evaluate(g, pc, k, a, nb0) for pc in cuts))

    out["k_needed_grow"] = _smallest_k(grow_at) if out["eligible_grow"] else np.nan
    out["k_needed_target"] = _smallest_k(target_at) if out["over_target"] and cuts else np.nan
    if cuts:
        r = evaluate(g, deep, k_strong, a, nb0)
        # extra customers a cut must bring to earn as much as no change, if they cost what today's customers cost
        unit = p0 * (1 + deep) - c0 - comm0 * (1 + deep) - adm0
        out["customers_needed"] = profit0 / unit - 1 if unit > 0 else np.inf
        out["customers_given"] = r["retained_exposure"] / base["retained_exposure"] - 1
        # fall in claims per customer the cut must bring (cheaper new customers) to reach the target
        vol = 1 + out["customers_given"]
        out["claims_cut_needed"] = 1 - (t * r["scenario_premium"] - r["expected_commission"] - r["expected_admin_expense"]) / (c0 * vol)
        out["claims_cut_given"] = 1 - r["expected_claims"] / (c0 * vol)
    return out


def decrease_check(df, a, book):
    rows = []
    for key, g in df.groupby(SEG):
        if len(g) < a["min_segment_policies"]:
            continue                                  # small segments take their group's price
        rows.append({"BOOK": book, **dict(zip(SEG, key)), "segment_id": " | ".join(key), "policies": len(g),
                     **decrease_check_segment(g, a, new_business_for(g, a), " | ".join(key))})
    return rows


def decrease_verdict(chk, opt, a):
    """One verdict per book: are decreases worth offering this company? 'worth it now' = the sensitivity cases
    already choose one; 'worth testing' = they would at a price reaction up to the high case; else not."""
    # 2026-12-14: the strongest believable reaction is the company's "high" case (DSS_CONFIG SENSITIVITY_HIGH), not a
    # separate number. 'worth it now' = the base case takes a decrease; 'worth testing' = only up to the high case
    cases = a["sensitivity_cases"]
    k_strong = k_max = max(cases.values())
    plan_case = "base" if "base" in cases else sorted(cases, key=cases.get)[len(cases) // 2]
    out = []
    for book, c in chk.groupby("BOOK"):
        o = opt[(opt["BOOK"] == book) & (opt["sensitivity_case"] == plan_case)]
        n_grow = int(o.loc[o["binding_constraint"] == "grow", "segment_id"].nunique())
        el, ov = c[c["eligible_grow"]], c[c["over_target"]]
        kg = float(el["k_needed_grow"].min()) if len(el) else np.inf
        kt = float(ov["k_needed_target"].min()) if len(ov) else np.inf
        if n_grow:
            verdict, why = "worth it now", f"{n_grow} segment(s) take a decrease in the {plan_case} case"
        elif el.empty:
            verdict, why = "not worth it", ("no segment is under target by more than twice its own standard error"
                                            if a["decrease_headroom"] == "data" else
                                            f"no segment is {a['decrease_headroom'] * 100:.2f} points or more under target")
        elif kg <= k_max:
            verdict, why = "worth testing", (f"decreases pay if a 10% increase loses {kg:.2f}% of renewers or more, "
                                             f"within the high case {k_max:.2f}% but above the {plan_case} case")
        else:
            verdict = "not worth it"
            why = ("a decrease never pays at any price reaction tested" if np.isinf(kg) else
                   f"decreases pay only if a 10% increase loses {kg:.2f}% of renewers or more, beyond the high case "
                   f"{k_max:.2f}%")
        n_target = int((ov["k_needed_target"] <= k_max).sum()) if len(ov) else 0
        best = ov.loc[(ov["claims_cut_needed"] - ov["claims_cut_given"]).idxmin()] if len(ov) else None
        out.append({"BOOK": book, "verdict": verdict, "reason": why, "segments_checked": len(c),
                    "segments_well_under_target": len(el), "segments_grow_now": n_grow,
                    "min_k_needed_grow": kg, "strongest_case_k": k_strong, "max_believable_k": k_max,
                    "segments_over_target": len(ov), "segments_target_by_decrease": n_target,
                    "min_k_needed_target": kt,
                    "closest_claims_cut_needed": np.nan if best is None else best["claims_cut_needed"],
                    "closest_claims_cut_given": np.nan if best is None else best["claims_cut_given"],
                    "new_customer_mix": "assumed (risk_gamma), not measured"})
    return pd.DataFrame(out)


# ------------------------------------------------------------------ MAIN
BOOKS_FILE = "fact_line_policy_pricing.csv"


def books():
    """(book, pricing file, renewal file, new-business file, motor rescaling) for every book there is."""
    out = [("Motor", os.path.join(BASE, "fact_policy_pricing.csv"), os.path.join(BASE, "fact_renewal_rates.csv"),
            os.path.join(BASE, "fact_new_business.csv"), True)]
    lines = os.path.join(BASE, BOOKS_FILE)
    if os.path.exists(lines):
        for b in sorted(pd.read_csv(lines, usecols=["BOOK"])["BOOK"].dropna().unique()):
            out.append((b, lines, os.path.join(BASE, "fact_line_renewal_rates.csv"),
                        os.path.join(BASE, "fact_line_new_business.csv"), False))
    return out


def prepare_book(a, book, path, renewal_path, nb_path, experience):
    """One book's priced policies, aligned as the optimizer uses them (also sets the book's state in `a`)."""
    a["renewal_path"] = renewal_path
    a["new_business"] = load_new_business(nb_path, None if experience else book)
    df, yr = load_policies(a, path, None if experience else book, experience)
    df = nb_average_premium(df, experience)       # P1-26 gap 4
    df = align_renewals(df, a) if experience else df.assign(ren_scale=1.0)   # P1-10: motor only (the lines' forecast has no split)
    if experience:
        a["motor_renewal_alignment"] = a["renewal_alignment"]
    df = align_to_forecast(df, a, book, experience)   # 6b: the no-change book on the Forecast page's class totals
    return df, yr


PRICE_SEARCH = (-0.99, 10.0)   # method constant: a price cannot fall to zero; the widest increase searched


def price_limits(df, a, step):
    """2026-12-14: the price grid's limits from the data, so no price range is typed in. Per credible segment
    (small segments take a parent group's price, a mix of these):
    top      - the first step at which the weakest-reaction case (smallest k, the one allowing the highest prices)
               keeps fewer renewers than the retention floor allows;
    win-back - the What-If range's bottom, the floor mirrored in customers: the first cut at which the same case wins
               back as many renewers as the floor lets a price lose (relative floor 0.89 -> 111% of no change);
    pays     - the optimizer's bottom: the first cut at which the strongest-reaction case (largest k) earns less than
               no change; no believable reaction makes a deeper cut pay, and every cut that pays lies above it.
    The grid runs from the deeper bottom to the highest top. Returns (bottom, top, win-back, pays)."""
    k_lo, k_hi = min(a["sensitivity_cases"].values()), max(a["sensitivity_cases"].values())
    rel = a["floor_basis"] == "relative"
    top = winback = pays = 0.0
    data_cred = a.get("segment_credibility") == "data"     # by class x type: what the data can tell apart, no size cut
    for _, g in df.groupby(CRED_COLLECTIVE if data_cred else SEG):
        if not data_cred and len(g) < a["min_segment_policies"]:
            continue
        e, rp, p0 = g["EXPOSURE_YEARS"].values, g["risk_pct"].values, g["p0"].values
        kept0, book = (e * p0).sum(), e.sum()

        def kept(pc):
            k = (e * retention_prob(pc, k_lo, rp, a, p0)).sum()
            return k / kept0 if rel else k / book
        pc = 0.0
        while pc < PRICE_SEARCH[1] and kept(pc) >= a["retention_floor"]:
            pc = round(pc + step, 4)
        top = max(top, pc)
        # mirror of the floor in customers: what the floor lets a price lose, won back by a cut
        gain = kept(0.0) + (kept(0.0) - a["retention_floor"])
        pc = -step
        while pc > PRICE_SEARCH[0] and kept(pc) < gain:
            pc = round(pc - step, 4)
        winback = min(winback, pc)
        nb0 = new_business_for(g, a)
        profit0 = evaluate(g, 0.0, k_hi, a, nb0)["underwriting_profit"]
        pc = -step
        while pc > PRICE_SEARCH[0] and evaluate(g, pc, k_hi, a, nb0)["underwriting_profit"] > profit0:
            pc = round(pc - step, 4)
        pays = min(pays, pc)
    return min(winback, pays), top, winback, pays


def run_book(a, book, path, renewal_path, nb_path, experience):
    """One book through the optimizer: (results, optimal picks, floor rows, policy year, priced policies)."""
    df, yr = prepare_book(a, book, path, renewal_path, nb_path, experience)
    a.setdefault("forecast_alignment_all", []).append(a["forecast_alignment"])
    print(f"[{book}] Policy year {yr}: {len(df):,} policies, "
          f"{df['base_premium'].sum():,.0f} baseline premium")
    p0_avg = float(np.average(df["p0"], weights=df["EXPOSURE_YEARS"]))
    print(f"Floors: {a['retention_floor']:.0%} segment / {a['portfolio_retention_floor']:.0%} portfolio, "
          + ("share of the no-change renewers kept (relative)" if a["floor_basis"] == "relative"
             else "share of the book kept (absolute)"))
    for case, k in a["sensitivity_cases"].items():
        print(f"  case {case:5s} {k:.2f}% of renewers lost at +10% (slope {effective_k(k, p0_avg, a):.2f} at "
              f"{p0_avg:.1%} renewal): implied arc elasticity at +10% = {implied_arc_elasticity(k, a, p0_avg):.2f}")

    # A. coverage of the credibility rule
    sizes = df.groupby(SEG).size()
    kept_keys = sizes[sizes >= a["min_segment_policies"]].index
    covered = df.set_index(SEG).loc[kept_keys, "base_premium"].sum()
    print(f"Segments: {len(sizes)} total, {len(kept_keys)} credible on their own "
          f"(>= {a['min_segment_policies']} policies) covering "
          f"{covered / df['base_premium'].sum():.0%} of premium; the rest borrow from a parent group")

    all_res, all_opt, all_floor = [], [], []
    parent_cache = {}
    for case, k in a["sensitivity_cases"].items():
        case_res, picks = choose_all_segments(df, case, k, a, parent_cache)
        all_floor += floor_sensitivity(picks, case_res, case, a)
        opt = portfolio_repair(picks, case_res, a)
        all_res.append(case_res)
        all_opt.append(opt)
    chk = decrease_check(df, a, book)              # P1-9: would a decrease ever pay for this book?
    return (pd.concat(all_res, ignore_index=True).assign(BOOK=book), pd.concat(all_opt, ignore_index=True).assign(BOOK=book),
            [dict(r, BOOK=book) for r in all_floor], yr, df, chk)


def main():
    a = ASSUMPTIONS
    res_parts, opt_parts, floor_rows, book_rows, chk_rows = [], [], [], [], []
    motor_df, yr = None, None
    # 2026-12-14: one price grid for every book (the What-If sliders list its values), its limits from the data
    a["baseline_renewal"] = company_renewal_rate()     # 2026-12-14: a book without measured rates takes this
    step, lims = _o.get("grid_step", 0.01), []
    for book, path, renewal_path, nb_path, experience in books():
        lims.append((book, *price_limits(prepare_book(a, book, path, renewal_path, nb_path, experience)[0], a, step)))
    a["premium_change_min"] = min(x[1] for x in lims)
    a["premium_change_max"] = max(x[2] for x in lims)
    a["premium_grid"] = price_grid(a["premium_change_min"], a["premium_change_max"], step)
    for b, lo, hi, wb, pay in lims:
        print(f"Price range {b}: top {hi:+.2%} (retention floor, low case); bottom {lo:+.2%} = deeper of "
              f"win-back {wb:+.2%} (floor mirrored in customers) and cuts that pay {pay:+.2%} (high case)")
    print(f"Price grid: {a['premium_change_min']:+.2%} to {a['premium_change_max']:+.2%} in {step:.2%} steps")
    for book, path, renewal_path, nb_path, experience in books():
        r, o, fl, y, df, chk = run_book(a, book, path, renewal_path, nb_path, experience)
        chk_rows += chk
        res_parts.append(r)
        opt_parts.append(o)
        floor_rows += fl
        book_rows.append({"BOOK": book, "POLICY_YEAR": y, "POLICIES": len(df),
                          "BASELINE_PREMIUM": float(df["base_premium"].sum()),
                          "MEASURED_RENEWAL": float(np.average(df["p0"], weights=df["EXPOSURE_YEARS"])),
                          "RENEWAL_SOURCE": a.get("renewal_source", ""),
                          "CLAIMS_BASIS": "motor GLM rescaled to its reserving" if experience
                          else "credible developed loss ratio (step 21), flat inside each segment"})
        if book == "Motor":
            motor_df, yr = df, y
    all_floor = floor_rows
    df = motor_df

    results = pd.concat(res_parts, ignore_index=True)
    opt = pd.concat(opt_parts, ignore_index=True)
    results["model_version"] = a["model_version"]
    results["scenario_date"] = pd.Timestamp.today().date()
    results["scenario_id"] = (results["segment_id"] + "|" + results["sensitivity_case"]
                              + "|" + results["premium_change"].map("{:+.2f}".format))

    opt = opt.rename(columns={
        "premium_change": "optimal_premium_change", "scenario_premium": "optimal_premium",
        "retention": "expected_retention", "frequency": "expected_frequency",
        "severity": "expected_severity", "expected_total_expenses": "expected_expenses",
        "underwriting_profit": "expected_profit"})
    opt["remaining_profitability_gap_pts"] = (
        (opt["combined_ratio"] - a["target_combined_ratio"]).clip(lower=0) * 100)
    opt["model_version"] = a["model_version"]
    opt["optimization_date"] = pd.Timestamp.today().date()
    keep = SEG + ["segment_id", "sensitivity_case", "optimal_premium_change", "optimal_premium",
                  "technical_change", "expected_retention", "retained_exposure",
                  "original_exposure", "expected_frequency", "expected_severity",
                  "expected_claims", "expected_commission", "expected_admin_expense",
                  "expected_expenses", "expected_profit", "profit_change",
                  "loss_ratio", "expense_ratio", "combined_ratio",
                  "nochange_premium", "nochange_claims", "nochange_expenses",
                  "nochange_profit", "nochange_combined_ratio", "nochange_retained_exposure",
                  "selection_note", "binding_constraint",
                  "credibility_level", "decision_source", "portfolio_floor_breached", "remaining_profitability_gap_pts",
                  "model_version", "optimization_date",
                  # E4 parts (2026-11-12), last: Power BI reads this file by position
                  "renewal_premium", "renewal_claims", "renewal_expenses", "nb_premium", "nb_claims", "nb_expenses",
                  "nochange_renewal_premium", "nochange_renewal_claims", "nochange_renewal_expenses",
                  "nochange_nb_premium", "nochange_nb_claims", "nochange_nb_expenses",
                  "BOOK"]                       # 2026-11-16: the book (motor, each other-lines department)
    opt = opt[keep]
    pd.DataFrame(book_rows).to_csv(os.path.join(BASE, "fact_optimizer_books.csv"), index=False, encoding="utf-8")

    added = ("price_reaction_reference_renewal", "floor_basis")     # 2026-11-11: after the original columns
    # P1-9's settings stay out of the run record: Power BI reads it by position (they are in config.toml)
    left_out = ("selection_rule", "new_business", "renewal_path", "renewal_source",
                "renewal_premium_basis", "renewal_alignment", "motor_renewal_alignment",
                "nochange_basis", "forecast_alignment", "forecast_alignment_all",
                "allow_decreases", "decrease_headroom", "nb_price_reaction", "segment_credibility")
    run = pd.DataFrame([{**{k: str(v) for k, v in a.items()
                            if k not in left_out and k not in added},
                         "policy_year": yr, "run_ts": pd.Timestamp.now(),
                         **{k: str(a[k]) for k in added},
                         "measured_renewal": float(np.average(df["p0"], weights=df["EXPOSURE_YEARS"]))}])
    # Power BI reads this file by column position: columns added after 2026-11-10 go last
    parts = ["renewal_premium", "renewal_claims", "renewal_expenses", "nb_premium", "nb_claims", "nb_expenses"]
    late = ["retention_vs_nochange"] + parts + [f"nochange_{c}" for c in parts] + ["BOOK", "book_policy_count", "nb_policy_count"]
    results = results[[c for c in results.columns if c not in late] + late]
    results.to_csv(os.path.join(BASE, "fact_scenario_results.csv"), index=False, encoding="utf-8")
    opt.to_csv(os.path.join(BASE, "fact_optimal_scenarios.csv"), index=False, encoding="utf-8")
    run.to_csv(os.path.join(BASE, "fact_optimizer_run.csv"), index=False, encoding="utf-8")
    floor_tbl = pd.DataFrame(all_floor)
    floor_tbl["model_version"] = a["model_version"]
    floor_tbl.to_csv(os.path.join(BASE, "fact_floor_sensitivity.csv"), index=False, encoding="utf-8")
    # P1-9: are decreases worth offering? One row per credible segment, one verdict per book
    chk = pd.DataFrame(chk_rows)
    verdict = decrease_verdict(chk, opt, a) if len(chk) else pd.DataFrame()
    chk.to_csv(os.path.join(BASE, "fact_decrease_check.csv"), index=False, encoding="utf-8")
    verdict.to_csv(os.path.join(BASE, "fact_decrease_verdict.csv"), index=False, encoding="utf-8")
    # 6b: each class's no-change book against the Forecast page's next 12 months (factors applied in step 09)
    parts_fa = [x for x in a.get("forecast_alignment_all", []) if len(x)]
    fa = pd.concat(parts_fa, ignore_index=True) if parts_fa else pd.DataFrame()
    fa_path = os.path.join(BASE, "fact_forecast_alignment.csv")
    if len(fa):
        fa.to_csv(fa_path, index=False, encoding="utf-8")
    elif os.path.exists(fa_path):
        os.remove(fa_path)
    # P1-10: motor's no-change renewals, book x measured rate against the Forecast page's (scale applied per segment)
    align = a.get("motor_renewal_alignment", pd.DataFrame())
    align_path = os.path.join(BASE, "fact_renewal_alignment.csv")
    if len(align):
        align.to_csv(align_path, index=False, encoding="utf-8")
    elif os.path.exists(align_path):
        os.remove(align_path)

    # A. portfolio summary by case
    print()
    for book, case in [(b, c) for b in opt["BOOK"].unique() for c in a["sensitivity_cases"]]:
        s = opt[(opt["sensitivity_case"] == case) & (opt["BOOK"] == book)]
        p0, p1 = s["nochange_premium"].sum(), s["optimal_premium"].sum()
        cr0 = (s["nochange_claims"].sum() + s["nochange_expenses"].sum()) / p0
        cr1 = (s["expected_claims"].sum() + s["expected_expenses"].sum()) / p1
        print(f"[{book} {case}] no-change profit={s['nochange_profit'].sum():,.0f} (CR {cr0:.1%})  "
              f"recommended profit={s['expected_profit'].sum():,.0f} (CR {cr1:.1%})  "
              f"change={s['profit_change'].sum():+,.0f}")
        print(f"       median change={s['optimal_premium_change'].median():+.0%}  "
              f"portfolio retention={port_retention(s):.1%}  "
              f"floor breached={bool(s['portfolio_floor_breached'].any())}")
        counts = s["binding_constraint"].value_counts()
        print("       binding: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
        prem = s.groupby("credibility_level")["nochange_premium"].sum() / p0
        print("       credibility (share of premium): "
              + ", ".join(f"{k}={v:.0%}" for k, v in prem.items()))

    print("\nPortfolio retention floor sensitivity")
    print(f"{'book':8s}{'case':6s}{'floor':>7s}{'retention':>11s}{'profit':>13s}{'CR':>8s}{'median':>8s}{'stepped':>9s}")
    for _, r in floor_tbl.iterrows():
        mark = "  <- selected" if r["is_selected_floor"] else ""
        print(f"{r['BOOK']:8s}{r['sensitivity_case']:6s}{r['portfolio_retention_floor']:>7.0%}"
              f"{r['portfolio_retention']:>11.1%}{r['expected_profit']:>13,.0f}"
              f"{r['combined_ratio']:>8.1%}{r['median_premium_change']:>+8.0%}"
              f"{r['segments_stepped_down']:>9d}{mark}")

    print("\nDecrease check (P1-9): would a price decrease ever pay?  -> fact_decrease_verdict.csv")
    for _, v in verdict.iterrows():
        print(f"  {v['BOOK']:8s} {v['verdict'].upper():14s} {v['reason']}")
        if v["segments_over_target"]:
            print(f"  {'':8s} {'':14s} over target: {v['segments_target_by_decrease']} of {v['segments_over_target']} "
                  f"reach it by a decrease; closest needs claims per customer {v['closest_claims_cut_needed']:.2%} lower, "
                  f"the strongest case gives {v['closest_claims_cut_given']:.2%} (new customers' risk is assumed)")


if __name__ == "__main__":
    main()