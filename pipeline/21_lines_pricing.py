"""
pipeline/21_lines_pricing.py
============================
Price change per class for the lines other than motor, from the rows step 20 kept. These lines have too few
claims for GLMs, so each class's loss ratio is blended with its department's by credibility.

  Experience   the last [lines] experience_years policy years up to the current year, skipping the class-years
               step 20 left out; written-year basis like motor (premium and claims of the policies written in
               the year)
  Claims       developed to ultimate (pipeline/lines_development.py: Bornhuetter-Ferguson with a Cape Cod loss
               ratio, from each department's own triangle). The still-to-come part is added to the capped claims
               scaled by the class's capped share, so the large-claim load is not counted twice. Without the
               triangles: incurred to date, not developed (DEVELOPMENT says which)
  Large claims each claim is capped as on the pages (large_claims.py); each class's own excess,
               over all its usable years, comes back as a load on its loss ratio
  Basis        gross of reinsurance (premium and claims, plan F2); the reinsurance cost is not an expense here,
               so the change is a gross technical indication until the manager decides gross or net
  Credibility  Buhlmann-Straub measured from the data (pipeline/credibility.py, 2026-12-15; was classical,
               sqrt(claims / [credibility] full_standard_claims)): Z = premium / (premium + K), K from each class's
               capped loss ratio relative to its department's, year by year; the class's loss ratio over the
               experience years is blended with a complement. With a [lines] benchmark_loss_ratio set for the
               department, the complement is the department blended with that benchmark. Without one, it is the
               class's own long-run loss ratio (all its usable years, same capping and large-claim load): a
               class's own longer record is a closer guide than other classes of its department (Fire is not
               Liabilities). A class with no long-run premium falls back to its department. Without a benchmark
               the price is marked low-confidence
  Price        indicated change = (credible loss ratio + commission ratio + [business] admin_expense_rate)
               / target combined ratio (dim_report_window, the same target as motor) - 1

A department with policies but no claims (step 20 "no claims data") gets its premium and nothing else.

Outputs: <facts>/fact_line_pricing.csv (one row per department x class),
         <facts>/fact_line_experience.csv (one row per department x class x policy year),
         <reports>/lines_pricing_report.md
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from large_claims import above, claim_list, line_caps, share_check, spread
from lines_development import develop
import recoveries
import credibility as credmod
import windows
from settings import S, current_year, commission_expense, admin_rate, safe_zone_status

# Premium and claims are both gross of reinsurance (plan F2); the cost of reinsurance is not in the expenses, so the
# change is the gross technical indication, not a recommendation, until the manager decides the basis
BASIS = "gross of reinsurance; reinsurance cost not included"
CLASS = ["DEPARTMENT", "CLASS_DESC"]


def _log(m: str) -> None:
    print(f"[lines pricing] {m}", flush=True)


def settings() -> dict:
    lines, biz, cred = S.config.get("lines", {}), S.config.get("business", {}), S.config.get("credibility", {})
    window = S.dims_dir / "dim_report_window.csv"
    target = (float(pd.read_csv(window)["TARGET_COMBINED_RATIO"].iloc[0]) if window.exists()
              else float(biz["target_combined_ratio"]))
    return {"years": int(lines.get("experience_years", 5)), "benchmark": dict(lines.get("benchmark_loss_ratio", {})),
            "admin": admin_rate(), "target": target}


SEGMENT_COLUMNS = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "POLICY_YEAR",
                   "EARNED_PREMIUM", "ULTIMATE_CLAIMS", "CLAIM_COUNT", "EXPOSURE_YEARS", "POLICY_COUNT",
                   "COMMISSION_SUM", "LOSS_RATIO", "COMMISSION_RATIO", "ADMIN_EXPENSE", "EXPENSE_RATIO",
                   "COMBINED_RATIO", "UW_PROFIT", "PURE_PREMIUM_PER_YEAR", "AVG_PREMIUM_PER_POLICY",
                   "BREAK_EVEN_TOTAL", "BREAK_EVEN_PER_EXPOSURE", "MAX_SAFE_DISCOUNT",
                   "SAFE_ZONE_STATUS", "CREDIBILITY_FLAG",
                   "CLAIMS_BASIS", "ACTUAL_ULTIMATE_CLAIMS", "ACTUAL_CLAIM_COUNT",
                   "MODEL_EXPECTED_CLAIMS", "MODEL_EXPECTED_CLAIM_COUNT",
                   "ULTIMATE_CLAIMS_GROSS", "RECOVERY_RECEIVED", "RECOVERY_ABOVE_CLAIM"]      # P1-11


def kept() -> tuple[pd.DataFrame, pd.DataFrame]:
    """The policies and claims step 20 kept, with the zone of the policy's office (same mapping as motor); a kept
    claim takes the zone of the policy step 20 matched it to (MATCHED_POLICY_NO, by either matching rule); one that
    matched no policy has no office, so it counts under "Unspecified" in its class and year."""
    from zone_mapping import map_office_to_zone
    p = pd.read_parquet(S.facts_dir / "fact_line_policy.parquet")
    c = pd.read_parquet(S.facts_dir / "fact_line_claim.parquet")
    p = p[p["EXCLUDE_REASON"] == ""].copy()
    c = c[c["EXCLUDE_REASON"] == ""].copy()
    zones = {o: map_office_to_zone(o).get("ZONE") for o in p["OFFICE_NAME"].dropna().unique()}
    p["ZONE"] = p["OFFICE_NAME"].map(zones).fillna("Unspecified")
    pz = (p.drop_duplicates(["POLICY_NO", "POLICY_YEAR"])[["POLICY_NO", "POLICY_YEAR", "ZONE", "POLICY_TYPE_DESC"]]
          .rename(columns={"POLICY_NO": "MATCHED_POLICY_NO", "POLICY_TYPE_DESC": "POLICY_TYPE_POL"}))
    c = c.merge(pz, on=["MATCHED_POLICY_NO", "POLICY_YEAR"], how="left")
    c["ZONE"] = c["ZONE"].fillna("Unspecified")
    # A matched claim is filed under its policy's type (the claim's own copy can be misspelt in the warehouse,
    # and a type no policy has would be missing from the report's Policy Type list); an unmatched one keeps its own.
    c["POLICY_TYPE_DESC"] = c.pop("POLICY_TYPE_POL").fillna(c["POLICY_TYPE_DESC"])
    return p, c


def segment_results(p: pd.DataFrame, c: pd.DataFrame, dev: pd.DataFrame) -> pd.DataFrame:
    """The other lines' results by zone x class x policy type x policy year, in the layout of motor's
    fact_segment_performance_by_year.csv (step 05) and with its formulas, so the report's segment pages read
    both. Written-year basis (EARNED_PREMIUM holds the year's written premium, as motor's on written_year);
    only the policies and claims step 20 kept (see kept()). ULTIMATE_CLAIMS and CLAIM_COUNT are developed to
    ultimate (`dev`, lines_development.develop); the recorded ones stay in ACTUAL_*. CLAIMS_BASIS as motor's
    (step 05): "Actual developed" up to the year before the current one, "Developed estimate" after; without
    triangles "Incurred, not developed"."""
    biz, cred = S.config["business"], S.config["credibility"]
    p = p.copy()
    p["EXPOSURE_YEARS"] = ((p["POLICY_EXPIRY_DATE"] - p["POLICY_EFFECTIVE_DATE"]).dt.days / 365.25).clip(lower=0)
    k = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "POLICY_YEAR"]
    df = (p.groupby(k).agg(EARNED_PREMIUM=("TOTAL_PREMIUM", "sum"), EXPOSURE_YEARS=("EXPOSURE_YEARS", "sum"),
                           POLICY_COUNT=("POLICY_NO", "size"), COMMISSION_SUM=("COMMISSION", "sum"))
          .join(c.groupby(k).agg(ACTUAL_ULTIMATE_CLAIMS=("INCURRED", "sum"), ACTUAL_CLAIM_COUNT=("CLM_NO", "size")),
                how="outer")
          .join(dev.groupby(k)[["ULTIMATE", "ULTIMATE_COUNT"]].sum(), how="outer")
          .reset_index().fillna({"EARNED_PREMIUM": 0.0, "EXPOSURE_YEARS": 0.0, "POLICY_COUNT": 0, "COMMISSION_SUM": 0.0,
                                 "ACTUAL_ULTIMATE_CLAIMS": 0.0, "ACTUAL_CLAIM_COUNT": 0}))
    df["ULTIMATE_CLAIMS"] = np.maximum(df["ULTIMATE"].fillna(df["ACTUAL_ULTIMATE_CLAIMS"]), df["ACTUAL_ULTIMATE_CLAIMS"])
    df["CLAIM_COUNT"] = np.maximum(df["ULTIMATE_COUNT"].fillna(df["ACTUAL_CLAIM_COUNT"]), df["ACTUAL_CLAIM_COUNT"]).round()
    # P1-11: Total Claims Amount = Paid + Outstanding + IBNR - Recovery received, as motor's step 05 (recoveries.py)
    rec = recoveries.by_key(c, k, "INCURRED")
    df = df.merge(rec, on=k, how="left").fillna({"RECOVERY_RECEIVED": 0.0, "RECOVERY_ABOVE_CLAIM": 0.0})
    df["ULTIMATE_CLAIMS_GROSS"] = df["ULTIMATE_CLAIMS"]
    df["ULTIMATE_CLAIMS"] = df["ULTIMATE_CLAIMS_GROSS"] - df["RECOVERY_RECEIVED"]
    P = df["EARNED_PREMIUM"]
    div = lambda a, b: np.where(b != 0, a / b.replace(0, np.nan), np.nan)
    df["COMMISSION_SUM"] = commission_expense(df["COMMISSION_SUM"])      # P1-25: the commission deducted (0 after commission)
    df["ADMIN_EXPENSE"] = P * admin_rate()      # 0 unless [business] include_admin
    df["LOSS_RATIO"] = div(df["ULTIMATE_CLAIMS"], P)
    df["COMMISSION_RATIO"] = div(df["COMMISSION_SUM"], P)
    charged = commission_expense(df["COMMISSION_SUM"])      # 0 when the premium is already after commission
    df["EXPENSE_RATIO"] = div(charged + df["ADMIN_EXPENSE"], P)
    df["COMBINED_RATIO"] = df["LOSS_RATIO"] + df["EXPENSE_RATIO"]
    df["UW_PROFIT"] = P - df["ULTIMATE_CLAIMS"] - charged - df["ADMIN_EXPENSE"]
    df["PURE_PREMIUM_PER_YEAR"] = div(df["ULTIMATE_CLAIMS"], df["EXPOSURE_YEARS"])
    df["AVG_PREMIUM_PER_POLICY"] = div(P, df["POLICY_COUNT"])
    df["BREAK_EVEN_TOTAL"] = ((df["ULTIMATE_CLAIMS"] * (1 + biz["risk_margin_rate"]) + charged)
                              / (1 - admin_rate()))
    df["BREAK_EVEN_PER_EXPOSURE"] = div(df["BREAK_EVEN_TOTAL"], df["EXPOSURE_YEARS"])
    df["MAX_SAFE_DISCOUNT"] = 1 - div(df["BREAK_EVEN_TOTAL"], P)
    cr = df["COMBINED_RATIO"]
    df["SAFE_ZONE_STATUS"] = safe_zone_status(cr)
    df["CREDIBILITY_FLAG"] = "Low"     # 2026-12-15: set from the class's measured credibility in main (High / Low)
    developed = dev["BASIS"].str.startswith("developed").any()
    df["CLAIMS_BASIS"] = (np.where(df["POLICY_YEAR"] < current_year()[1], "Actual developed", "Developed estimate")
                          if developed else "Incurred, not developed")
    df["MODEL_EXPECTED_CLAIMS"] = df["MODEL_EXPECTED_CLAIM_COUNT"] = np.nan
    for col in ("POLICY_COUNT", "CLAIM_COUNT", "ACTUAL_CLAIM_COUNT"):
        df[col] = df[col].astype(int)
    return df[SEGMENT_COLUMNS].sort_values(k).reset_index(drop=True)


BOOTSTRAP = 200      # method constant: resamples of the years for a loss ratio's standard error (as step 09's motor)


def lr_standard_error(e: pd.DataFrame, cls: pd.DataFrame) -> np.ndarray:
    """2026-12-16: standard error of each class's credible loss ratio, from the data: its usable years resampled
    (BOOTSTRAP times) for the class's own capped loss ratio and for its department's, combined by the credibility
    weight: sqrt((Z SE_own)^2 + ((1 - Z) SE_department)^2). One year only: not measurable (NaN). Step 09 reads it for
    "well under target" (decrease_headroom = "data"). The department's error stands for the complement's, whichever
    complement the class uses."""
    rng = np.random.default_rng(0)

    def boot(g: pd.DataFrame) -> float:
        y = g.groupby("POLICY_YEAR")[["CAPPED", "PREMIUM_USED"]].sum()
        if len(y) < 2:
            return np.nan
        idx = rng.integers(0, len(y), size=(BOOTSTRAP, len(y)))
        c, p = y["CAPPED"].to_numpy()[idx].sum(axis=1), y["PREMIUM_USED"].to_numpy()[idx].sum(axis=1)
        return float(np.nanstd(np.where(p > 0, c / np.where(p > 0, p, 1), np.nan)))

    se_own = e.groupby(CLASS).apply(boot, include_groups=False)
    se_dep = e.groupby("DEPARTMENT").apply(boot, include_groups=False)
    own = se_own.reindex(pd.MultiIndex.from_frame(cls[CLASS])).to_numpy()
    dep = cls["DEPARTMENT"].map(se_dep).to_numpy()
    z = cls["CREDIBILITY_Z"].to_numpy()
    return np.sqrt((z * own) ** 2 + ((1 - z) * dep) ** 2)


def main() -> None:
    qpath = S.facts_dir / "fact_line_quality.csv"
    if not qpath.exists():
        _log("no fact_line_quality.csv (step 20 found no other-lines extract): nothing to do")
        return
    cfg = settings()
    _, cur = current_year()
    q = pd.read_csv(qpath)
    claims = pd.read_parquet(S.facts_dir / "fact_line_claim.parquet")
    first = cur - cfg["years"] + 1
    used = claims[(claims["EXCLUDE_REASON"] == "")].copy()
    kp, kc = kept()
    dev = develop(kp, kc)
    k = CLASS + ["POLICY_YEAR"]
    still = dev.groupby(k)[["RECORDED", "ULTIMATE"]].sum()
    still["IBNR"] = (still["ULTIMATE"] - still["RECORDED"]).clip(lower=0)

    # Large claims: capped as the pages do (large_claims.py); excess load over all its usable years
    caps = line_caps(used)
    used["EXCESS"] = above(used["INCURRED"], caps)
    used["CAPPED"] = used["INCURRED"] - used["EXCESS"]
    newest = used.assign(CAP=caps).sort_values("ACC_DATE", na_position="first")
    cap = newest.groupby(CLASS)["CAP"].last()                  # shown: the class's newest cap
    # Each class carries its own large claims, spread over all its usable years (a long run, so one large
    # claim is not charged to the years it happened in, nor to another class of the department)
    yr = q[q["YEAR_STATUS"] == "used"]
    load = (used.groupby(CLASS)["EXCESS"].sum()
            / yr.groupby(CLASS)["PREMIUM_USED"].sum()).rename("EXCESS_LOAD")

    # Experience by class and year; the still-to-come part goes on the capped claims at the class's capped share
    # (over its usable years), so the large-claim load is not counted twice
    capped_share = (used.groupby(CLASS)["CAPPED"].sum() / used.groupby(CLASS)["INCURRED"].sum().replace(0, np.nan)
                    ).fillna(1.0).rename("CAPPED_SHARE")
    exp = (q[k + ["YEAR_STATUS", "PREMIUM_USED", "COMMISSION_USED"]]
           .merge(used.groupby(k).agg(CLAIMS=("CLM_NO", "size"), INCURRED=("INCURRED", "sum"),
                                      CAPPED=("CAPPED", "sum")).reset_index(), on=k, how="left")
           .fillna({"CLAIMS": 0, "INCURRED": 0.0, "CAPPED": 0.0}))
    exp = exp.join(still["IBNR"], on=k).join(capped_share, on=CLASS).fillna({"IBNR": 0.0, "CAPPED_SHARE": 1.0})
    exp["USED"] = exp["YEAR_STATUS"] == "used"
    exp.loc[~exp["USED"], "IBNR"] = 0.0
    exp["ULTIMATE"] = exp["INCURRED"] + exp["IBNR"]
    exp["CAPPED"] = exp["CAPPED"] + exp["IBNR"] * exp["CAPPED_SHARE"]          # capped and developed
    # P1-11: the recovery received comes off the developed claims (the price level follows the manager's claims
    # formula); taken off the capped part, as the large-claim load stays gross like the caps (recoveries.py)
    exp = exp.merge(recoveries.by_key(used, k, "INCURRED")[k + ["RECOVERY_RECEIVED"]], on=k, how="left")
    exp["RECOVERY_RECEIVED"] = exp["RECOVERY_RECEIVED"].fillna(0.0).where(exp["USED"], 0.0)
    exp["ULTIMATE"] = exp["ULTIMATE"] - exp["RECOVERY_RECEIVED"]
    exp["CAPPED"] = (exp["CAPPED"] - exp["RECOVERY_RECEIVED"]).clip(lower=0.0)
    exp["LOSS_RATIO"] = np.where(exp["USED"] & (exp["PREMIUM_USED"] > 0), exp["ULTIMATE"] / exp["PREMIUM_USED"], np.nan)
    # The class's own long run (every usable year, capped and developed, its large claims loaded back): the
    # complement when its department has no benchmark
    run = exp[exp["USED"]].groupby(CLASS).agg(L_PREMIUM=("PREMIUM_USED", "sum"), L_CAPPED=("CAPPED", "sum"),
                                              L_CLAIMS=("CLAIMS", "sum"), L_FIRST=("POLICY_YEAR", "min"),
                                              L_LAST=("POLICY_YEAR", "max"))
    run["LONG_RUN_LR"] = (run["L_CAPPED"] / run["L_PREMIUM"].where(run["L_PREMIUM"] > 0)
                          + load.reindex(run.index).fillna(0.0))
    # credibility from the data: every usable year up to cur, each class's capped loss ratio against its department's
    hist = exp[exp["USED"] & (exp["POLICY_YEAR"] <= cur)].assign(
        CLR=lambda d: d["CAPPED"] / d["PREMIUM_USED"].where(d["PREMIUM_USED"] > 0))
    k_cls = credmod.k_by_group(hist, CLASS, "POLICY_YEAR", "CLR", "PREMIUM_USED", "DEPARTMENT")
    dh = hist.groupby(["DEPARTMENT", "POLICY_YEAR"])[["CAPPED", "PREMIUM_USED"]].sum().reset_index()
    dh["CLR"] = dh["CAPPED"] / dh["PREMIUM_USED"].where(dh["PREMIUM_USED"] > 0)
    k_dep = credmod.k_from_periods(dh, ["DEPARTMENT"], "POLICY_YEAR", "CLR", "PREMIUM_USED")[0]
    _log(credmod.describe_by("class credibility", k_cls, "SAR of premium") + "; "
         + credmod.describe("department credibility", k_dep, "SAR of premium"))
    # experience years per department: [lines] experience_years unless its own history clearly says otherwise
    n_dep = windows.by_group(dh, "DEPARTMENT", "POLICY_YEAR", "CLR", "PREMIUM_USED", cfg["years"], _log, "experience years")
    start = lambda d: cur + 1 - d["DEPARTMENT"].map(n_dep).fillna(cfg["years"]).astype(int)
    first = cur + 1 - max(n_dep.values(), default=cfg["years"])                 # the earliest, for the texts
    # one window per department (user 2026-12-20): step 22's forecast reads it, so price and forecast use the same years
    pd.DataFrame({"DEPARTMENT": list(n_dep), "EXPERIENCE_YEARS": list(n_dep.values()), "DEFAULT_YEARS": cfg["years"]}
                 ).to_csv(S.facts_dir / "fact_line_experience_years.csv", index=False, encoding="utf-8")
    exp = exp[(exp["POLICY_YEAR"] >= start(exp)) & (exp["POLICY_YEAR"] <= cur)].copy()
    codes = q.groupby(CLASS)["CLASS_NO"].first().reset_index()        # the warehouse's class code
    exp = exp.merge(codes, on=CLASS, how="left")
    exp[[c for c in exp.columns if c not in ("IBNR", "ULTIMATE", "CAPPED_SHARE")] + ["IBNR", "ULTIMATE"]].to_csv(
        S.facts_dir / "fact_line_experience.csv", index=False, encoding="utf-8")

    e = exp[exp["USED"]]
    cls = e.groupby(CLASS).agg(FIRST_YEAR=("POLICY_YEAR", "min"), LAST_YEAR=("POLICY_YEAR", "max"),
                               N_YEARS=("POLICY_YEAR", "nunique"), PREMIUM=("PREMIUM_USED", "sum"),
                               COMMISSION=("COMMISSION_USED", "sum"), CLAIMS=("CLAIMS", "sum"),
                               INCURRED=("INCURRED", "sum"), IBNR=("IBNR", "sum"),
                               CAPPED=("CAPPED", "sum")).reset_index()
    cls = cls.join(cap, on=CLASS).join(load, on=CLASS).fillna({"EXCESS_LOAD": 0.0})
    cls["LOSS_RATIO"] = np.where(cls["PREMIUM"] > 0, cls["CAPPED"] / cls["PREMIUM"] + cls["EXCESS_LOAD"], np.nan)
    cls["CREDIBILITY_Z"] = credmod.weight_by(cls["PREMIUM"], cls["DEPARTMENT"], k_cls)

    # Department complement: its own experience, leaning on its benchmark when one is set
    cls["LOADED"] = cls["CAPPED"] + cls["EXCESS_LOAD"] * cls["PREMIUM"]
    dep = cls.groupby("DEPARTMENT").agg(D_PREMIUM=("PREMIUM", "sum"), D_LOADED=("LOADED", "sum"),
                                        D_CLAIMS=("CLAIMS", "sum"))
    dep["D_LR"] = dep["D_LOADED"] / dep["D_PREMIUM"].replace(0, np.nan)
    dep["D_Z"] = credmod.weight(dep["D_PREMIUM"], k_dep)
    bench = pd.Series(cfg["benchmark"], dtype=float)
    dep["BENCHMARK"] = bench.reindex(dep.index)
    dep["COMPLEMENT_LR"] = np.where(dep["BENCHMARK"].notna(),
                                    dep["D_Z"] * dep["D_LR"] + (1 - dep["D_Z"]) * dep["BENCHMARK"], dep["D_LR"])
    dep["COMPLEMENT_SOURCE"] = np.where(dep["BENCHMARK"].notna(), "department blended with its benchmark",
                                        "department experience only (no benchmark set)")
    cls = cls.join(dep[["COMPLEMENT_LR", "COMPLEMENT_SOURCE"]], on="DEPARTMENT")
    cls = cls.join(run[["LONG_RUN_LR", "L_CLAIMS", "L_FIRST", "L_LAST"]], on=CLASS)
    own = cls["DEPARTMENT"].map(dep["BENCHMARK"]).isna() & cls["LONG_RUN_LR"].notna()
    cls.loc[own, "COMPLEMENT_LR"] = cls.loc[own, "LONG_RUN_LR"]
    cls.loc[own, "COMPLEMENT_SOURCE"] = ("class's own long run " + cls.loc[own, "L_FIRST"].astype(int).astype(str) + "-"
                                         + cls.loc[own, "L_LAST"].astype(int).astype(str) + " ("
                                         + cls.loc[own, "L_CLAIMS"].astype(int).astype(str) + " claims; no benchmark set)")
    cls.loc[cls["COMPLEMENT_SOURCE"].str.startswith("department experience"), "COMPLEMENT_SOURCE"] =         "department experience only (no benchmark set, no long-run premium)"
    cls["CREDIBLE_LR"] = cls["CREDIBILITY_Z"] * cls["LOSS_RATIO"] + (1 - cls["CREDIBILITY_Z"]) * cls["COMPLEMENT_LR"]
    cls["CREDIBLE_LR_SE"] = lr_standard_error(e, cls)
    cls["COMMISSION_RATIO"] = cls["COMMISSION"] / cls["PREMIUM"].replace(0, np.nan)
    cls["ADMIN_RATIO"] = cfg["admin"]
    cls["COMBINED_RATIO"] = cls["CREDIBLE_LR"] + commission_expense(cls["COMMISSION_RATIO"]) + cls["ADMIN_RATIO"]
    cls["TARGET_COMBINED_RATIO"] = cfg["target"]
    cls["INDICATED_CHANGE"] = cls["COMBINED_RATIO"] / cfg["target"] - 1
    # the part of the experience above the caps; the change rests on a few claims when a year of its window has a
    # share unusual for the class (large_claims.share_check, judged against all the class's years)
    inw = (used["POLICY_YEAR"] >= start(used)) & (used["POLICY_YEAR"] <= cur)
    big = used[inw].groupby(CLASS)["EXCESS"].sum()
    cls["LARGE_SHARE"] = (big.reindex(pd.MultiIndex.from_frame(cls[CLASS])).fillna(0.0).to_numpy()
                          / cls["INCURRED"].where(cls["INCURRED"] > 0))
    yrs = share_check(used.rename(columns={"INCURRED": "RECORDED"}), "CLASS_DESC")
    yrs = yrs[yrs["OVER_LIMIT"]].merge(used[CLASS].drop_duplicates(), left_on="LINE", right_on="CLASS_DESC")
    yrs = yrs[(yrs["POLICY_YEAR"] >= start(yrs)) & (yrs["POLICY_YEAR"] <= cur)]
    cls["LARGE_DEPENDENT"] = cls["CLASS_DESC"].isin(set(yrs["CLASS_DESC"]))
    for r in yrs.itertuples():
        _log(f"{r.CLASS_DESC} {r.POLICY_YEAR}: large claims {r.SHARE:.2%} of claims, unusual for it (limit {r.LIMIT:.2%})")
    # 2026-12-15: credible = its own experience counts more than the complement (no "full" credibility any more)
    cls["STATUS"] = np.where(cls["CREDIBILITY_Z"] >= credmod.HIGH, "credible",
                             np.where(cls["DEPARTMENT"].map(dep["BENCHMARK"]).isna(),
                                      "low confidence: no benchmark", "partly credible"))
    cls.loc[cls["LARGE_DEPENDENT"] & ~cls["STATUS"].str.startswith("low"), "STATUS"] = "low confidence: a few large claims"
    cls["DEVELOPMENT"] = cls["DEPARTMENT"].map(dev.groupby("DEPARTMENT")["BASIS"].first())
    cls["BASIS"] = BASIS

    # Every class in the extract gets a row; those with nothing usable say why, with empty figures
    allc = q.groupby(CLASS).agg(PREMIUM_ALL=("PREMIUM", "sum"), STATUSES=("YEAR_STATUS", lambda s: set(s))).reset_index()
    out = allc.merge(cls, on=CLASS, how="left")
    nothing = out["PREMIUM"].isna()
    out.loc[nothing, "STATUS"] = np.where(out.loc[nothing, "STATUSES"].map(lambda s: "no claims data" in s),
                                          "no claims data", f"no usable years in {first}-{cur}")
    out["YEARS_USED"] = np.where(out["N_YEARS"].notna(),
                                 out["FIRST_YEAR"].astype("Int64").astype(str) + "-" + out["LAST_YEAR"].astype("Int64").astype(str)
                                 + " (" + out["N_YEARS"].astype("Int64").astype(str) + " years)", "")
    cols = CLASS + ["STATUS", "YEARS_USED", "N_YEARS", "PREMIUM_ALL", "PREMIUM", "CLAIMS", "INCURRED", "IBNR", "CAPPED",
                    "CAP",
                    "EXCESS_LOAD", "LARGE_SHARE", "LARGE_DEPENDENT", "LOSS_RATIO", "CREDIBILITY_Z", "LONG_RUN_LR", "COMPLEMENT_LR", "COMPLEMENT_SOURCE", "CREDIBLE_LR",
                    "COMMISSION_RATIO", "ADMIN_RATIO", "COMBINED_RATIO", "TARGET_COMBINED_RATIO", "INDICATED_CHANGE",
                    "DEVELOPMENT", "BASIS", "CREDIBLE_LR_SE"]
    out = out.merge(codes, on=CLASS, how="left")
    out = out[cols + ["CLASS_NO"]].rename(columns={"CAPPED": "INCURRED_CAPPED", "CAP": "LARGE_LOSS_CAP"}).sort_values(CLASS)
    out.to_csv(S.facts_dir / "fact_line_pricing.csv", index=False, encoding="utf-8")
    seg = segment_results(kp, kc, dev)
    # 2026-12-15: High / Low from the class's measured credibility (High when its own experience counts at least as
    # much as its complement)
    z_cls = cls.set_index("CLASS_DESC")["CREDIBILITY_Z"]
    seg["CREDIBILITY_FLAG"] = credmod.level(seg["CLASS_DESC"].map(z_cls))
    # The large-claims part of each segment, for the pages that leave it out (prices above use the same caps)
    k4 = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "POLICY_YEAR"]
    caps = line_caps(kc)
    xc = kc.assign(LARGE_CLAIMS=above(kc["INCURRED"], caps), LARGE_PAID=above(kc["TOTAL_PAID"], caps))
    part = xc.groupby(k4)[["LARGE_CLAIMS", "LARGE_PAID"]].sum().reindex(pd.MultiIndex.from_frame(seg[k4]), fill_value=0.0)
    part.insert(1, "LARGE_REPORTED", part["LARGE_CLAIMS"])
    # charged back per class: rolling rate over its spread years, by the premium already run off
    yc = (dev.groupby(k)[["PREMIUM", "RECORDED"]].sum()
          .join(dev.assign(EXPOSED=dev["PREMIUM"] * dev["SHARE_COST"]).groupby(k)["EXPOSED"].sum())
          .join(xc.groupby(k).agg(EXCESS=("LARGE_CLAIMS", "sum"), PAID=("LARGE_PAID", "sum"))).fillna(0.0).reset_index())
    yc = spread(yc, "CLASS_DESC", cur, "DEPARTMENT", "long_run")   # rolling; a thin window leans on the class's own long run
    chk = share_check(yc, "CLASS_DESC")
    per = yc["SPREAD"] / yc["PREMIUM"].where(yc["PREMIUM"] > 0)
    per.index = pd.MultiIndex.from_frame(yc[["CLASS_DESC", "POLICY_YEAR"]])
    part = part.reset_index()
    at = pd.MultiIndex.from_frame(seg[["CLASS_DESC", "POLICY_YEAR"]])
    per_paid = pd.Series((yc["PAID_SPREAD"] / yc["PREMIUM"].where(yc["PREMIUM"] > 0)).to_numpy(), index=per.index).reindex(at).to_numpy()
    per = per.reindex(at).to_numpy()
    part["LARGE_SPREAD_PAID"] = np.where(np.isnan(per), part["LARGE_PAID"], seg["EARNED_PREMIUM"].to_numpy() * per_paid)
    part["LARGE_SPREAD"] = np.where(np.isnan(per), part["LARGE_CLAIMS"], seg["EARNED_PREMIUM"].to_numpy() * per)   # no premium: stays
    rate = yc.set_index(["CLASS_DESC", "POLICY_YEAR"])["RATE"]
    part["SPREAD_RATE"] = rate.reindex(at).to_numpy()
    src = yc.set_index(["CLASS_DESC", "POLICY_YEAR"])["SPREAD_SOURCE"]
    part["SPREAD_SOURCE"] = src.reindex(at).to_numpy()
    part["LARGE_DEPENDENT"] = chk.set_index(["LINE", "POLICY_YEAR"])["OVER_LIMIT"].reindex(at, fill_value=False).to_numpy()
    part.to_csv(S.facts_dir / "fact_line_claims_large.csv", index=False, encoding="utf-8")
    # a sum insured not above the premium is a placeholder, not a limit
    si = kp[kp["SUM_INSURED"] > kp["TOTAL_PREMIUM"]].groupby(["POLICY_NO", "POLICY_YEAR"])["SUM_INSURED"].max()
    si = pd.Series(si.reindex(pd.MultiIndex.from_frame(kc[["MATCHED_POLICY_NO", "POLICY_YEAR"]])).to_numpy(), index=kc.index)
    claim_list(kc, "INCURRED", kc["CLASS_DESC"], caps, current_year()[0], si).to_csv(
        S.facts_dir / "fact_line_large_claims.csv", index=False, encoding="utf-8")
    chk.to_csv(S.facts_dir / "fact_line_large_claims_check.csv", index=False, encoding="utf-8")
    for r in chk[chk["OVER_LIMIT"] & chk["POLICY_YEAR"].between(first, cur)].itertuples():
        _log(f"WARNING large claims are {r.SHARE:.0%} of {r.LINE} {r.POLICY_YEAR}: look before leaving them out")
    seg.to_csv(S.facts_dir / "fact_line_segment_performance_by_year.csv", index=False, encoding="utf-8")
    now = seg[seg["POLICY_YEAR"] == cur]
    _log(f"segment results: {len(seg):,} zone x class x type x year rows; {cur}: premium {now['EARNED_PREMIUM'].sum() / 1e6:,.1f}M, "
         f"claims {now['ULTIMATE_CLAIMS'].sum() / 1e6:,.1f}M in {now['CLASS_DESC'].nunique()} classes")

    S.reports_dir.mkdir(parents=True, exist_ok=True)
    with open(S.reports_dir / "lines_pricing_report.md", "w", encoding="utf-8") as f:
        f.write(f"# Other lines: indicated price change\n\nExperience {first}-{cur} (written year), target combined ratio "
                f"{cfg['target']:.0%}, admin {cfg['admin']:.0%}, credibility measured from the data (Buhlmann-Straub). Claims: "
                f"{'; '.join(f'{d} {b}' for d, b in dev.groupby('DEPARTMENT')['BASIS'].first().items())}. **Basis: {BASIS}**: the change is an indication, not a "
                "recommendation, until gross or net pricing is decided.\n\n| Department | Class | Status | Years | Premium | Claims | Loss ratio | "
                "Z | Credible LR | Combined | Change |\n|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|\n")
        for r in out.itertuples():
            pct = lambda v: "" if pd.isna(v) else f"{v:.1%}"
            f.write(f"| {r.DEPARTMENT} | {r.CLASS_DESC} | {r.STATUS} | {r.YEARS_USED} | "
                    f"{'' if pd.isna(r.PREMIUM) else f'{r.PREMIUM / 1e6:,.1f}M'} | "
                    f"{'' if pd.isna(r.CLAIMS) else f'{r.CLAIMS:,.0f}'} | {pct(r.LOSS_RATIO)} | "
                    f"{'' if pd.isna(r.CREDIBILITY_Z) else f'{r.CREDIBILITY_Z:.2f}'} | {pct(r.CREDIBLE_LR)} | "
                    f"{pct(r.COMBINED_RATIO)} | {'' if pd.isna(r.INDICATED_CHANGE) else f'{r.INDICATED_CHANGE:+.1%}'} |\n")

    _log(f"{len(out)} classes; experience {first}-{cur}; target {cfg['target']:.0%}")
    for r in out.itertuples():
        if pd.isna(r.INDICATED_CHANGE):
            _log(f"  {r.DEPARTMENT} / {r.CLASS_DESC}: {r.STATUS}")
        else:
            _log(f"  {r.DEPARTMENT} / {r.CLASS_DESC}: {r.YEARS_USED}, premium {r.PREMIUM / 1e6:,.1f}M, {r.CLAIMS:,.0f} claims, "
                 f"LR {r.LOSS_RATIO:.1%}, Z {r.CREDIBILITY_Z:.2f} -> credible {r.CREDIBLE_LR:.1%}, combined "
                 f"{r.COMBINED_RATIO:.1%}, change {r.INDICATED_CHANGE:+.1%} ({r.STATUS})")


if __name__ == "__main__":
    main()
