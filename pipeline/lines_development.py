"""
pipeline/lines_development.py
=============================
Claims to ultimate for the lines other than motor, the same method as motor's reserving (step 14):

    ultimate = recorded + premium x expected loss ratio x (1 - share expected to be recorded by now)

  - recorded: incurred (paid + case reserve) of the claims step 20 kept, accidents up to the valuation quarter;
    later ones (the part-quarter the extract runs into) are left to the "still to come" term
  - share expected to be recorded: each policy's premium is earned day by day over its cover; each accident
    quarter is recorded at 1 / its chain-ladder factor to ultimate (pipeline/development.py) from the department's
    own triangle (sql/lines_claims_dev_*.sql) blended with the pooled other-lines triangle by its signal over its
    noise: share = pooled + Z x (own - pooled), Z = d^2 / (d^2 + se^2) at each accident quarter, se the own share's
    standard error (accident quarters resampled, BOOT_REPS times), as the new-business relativity in step 07. A
    steady department keeps its own pattern; a thin one, whose difference is mostly noise, takes the pooled one.
    ([lines] dev_pattern = a number: the old switch, own triangle from that many reported claims.) Quarters after
    the valuation have nothing recorded yet. Only classes whose
    triangle adds up to their claims in the extract (within RECONCILE_TOLERANCE) build the patterns; the others
    are developed with them. A share above 1 (incurred falling as case reserves are released) counts as 1. So "still to
    come" covers late reporting and cover not yet run
  - expected loss ratio: Cape Cod per class over its latest CAPE_COD_YEARS usable policy years, blended toward the
    class's own Cape Cod over all its usable years, which is blended toward its department's; Buhlmann-Straub
    credibility measured from the data at each step (pipeline/credibility.py, 2026-12-15; was classical on the claim
    count, [credibility] full_standard_claims), separately for the loss ratio and the claims per riyal
  - claim counts the same way, with the reported-count triangle

Without the triangles the recorded figures are the ultimate and the basis says "not developed".
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from development import cdf, cumulative, reported_share, valuation_quarter
from settings import S, current_year
import credibility as cred
import windows

CAPE_COD_YEARS = 3              # method constants, as step 14
BOOT_REPS = 200                 # method constant: resamples for the standard error of a department's pattern


def dev_pattern() -> str | int:
    """'credibility' (default): own blended with pooled by signal over noise; a number: the old claim-count switch."""
    v = S.config.get("lines", {}).get("dev_pattern", "credibility")
    return v if v == "credibility" else int(v)


def _share_se(tri: pd.DataFrame, col: str, last_q: pd.Period) -> pd.Series:
    """Standard error of a triangle's recorded share by accident quarter: accident quarters resampled (seed fixed)."""
    aqs, cum, age = cumulative(tri, col, last_q)
    rng = np.random.default_rng(0)
    sims = np.array([1.0 / cdf(cum[i], age[i]) for i in
                     (np.sort(rng.integers(0, len(age), len(age))) for _ in range(BOOT_REPS))])
    return pd.Series(sims.std(axis=0, ddof=1)[age], index=aqs)


def _blend(own: pd.Series, se: pd.Series, pooled: pd.Series) -> tuple[pd.Series, float]:
    """pooled + Z x (own - pooled), Z = d^2 / (d^2 + se^2) per accident quarter; also the premium-free mean Z."""
    own, se = own.reindex(pooled.index), se.reindex(pooled.index)
    d = (own - pooled).fillna(0.0)
    v = d * d + se.fillna(0.0) ** 2
    z = (d * d / v.where(v > 0)).fillna(0.0)
    return pooled + z * d, float(z.mean())
# Method constant: a class's triangle total must be within this of its claims in the extract. A data check, not a
# noise test (there are too few classes to measure a spread). 2026-12-21 on Oracle: the classes that agree are within
# 0-9% (cost) and 0-9% (count); the two that do not are 65% and 164% out, so any tolerance from 10% to 64% gives the
# same patterns.
RECONCILE_TOLERANCE = 0.10
TRIANGLES = {"COST": ("lines_claims_dev_incurred", "INCURRED_CHANGE"),
             "COUNT": ("lines_claims_dev_reported", "CLAIMS_REPORTED")}
KEY = ["DEPARTMENT", "CLASS_DESC", "ZONE", "POLICY_TYPE_DESC", "POLICY_YEAR"]


def _log(m: str) -> None:
    print(f"[lines development] {m}", flush=True)


def available() -> bool:
    return bool(S.raw_dir) and all((S.raw_dir / f"{n}.parquet").exists() for n, _ in TRIANGLES.values())


def _reconciled(tri: pd.DataFrame, col: str, measure: str) -> set:
    """Classes whose triangle total agrees with their claims in the extract (same accident period) within
    RECONCILE_TOLERANCE. A triangle that does not add up to its own claims is not a pattern for them."""
    claims = pd.read_parquet(S.facts_dir / "fact_line_claim.parquet", columns=["CLASS_NO", "ACC_DATE", "INCURRED", "CLM_NO"])
    claims = claims[claims["ACC_DATE"] >= pd.to_datetime(tri["ACC_QUARTER"]).min()]
    extract = (claims.groupby("CLASS_NO")["INCURRED"].sum() if measure == "COST"
               else claims.groupby("CLASS_NO")["CLM_NO"].size()).astype(float)
    total = tri.groupby("CLASS_NO")[col].sum()
    gap = (total - extract.reindex(total.index).fillna(0.0)).abs() / extract.reindex(total.index).abs().replace(0, np.nan)
    ok = set(gap[gap <= RECONCILE_TOLERANCE].index)
    for cls_no, g in gap.items():
        if cls_no not in ok:
            _log(f"{measure.lower()} triangle of class {cls_no} does not reconcile with its claims "
                 f"({total[cls_no]:,.0f} vs {extract.get(cls_no, 0):,.0f}): its claims take the reconciled classes' pattern")
    return ok


def _shares(last_q: pd.Period) -> tuple[dict[str, dict[str, pd.Series]], dict[str, dict[str, str]]]:
    """Reported share by accident quarter, per measure and department, and where each came from. Only classes whose
    triangle reconciles build a pattern; a department's own is blended with the pooled pattern of every reconciled
    class by its signal over its noise (dev_pattern)."""
    out, source = {}, {}
    for measure, (name, col) in TRIANGLES.items():
        tri = pd.read_parquet(S.raw_dir / f"{name}.parquet")
        count_tri = pd.read_parquet(S.raw_dir / f"{TRIANGLES['COUNT'][0]}.parquet")
        ok = _reconciled(tri, col, measure)
        good = tri[tri["CLASS_NO"].isin(ok)]
        n = count_tri[count_tri["CLASS_NO"].isin(ok)].groupby("DEPARTMENT")["CLAIMS_REPORTED"].sum()
        out[measure] = {"__pooled__": reported_share(good, col, last_q) if len(good) else None}
        source[measure] = {}
        mode = dev_pattern()
        pooled = out[measure]["__pooled__"]
        for dept in tri["DEPARTMENT"].unique():
            own = good[good["DEPARTMENT"] == dept]
            if mode == "credibility" and len(own) and pooled is not None:
                share, z = _blend(reported_share(own, col, last_q), _share_se(own, col, last_q), pooled)
                out[measure][dept] = share
                source[measure][dept] = f"own triangle blended with the pooled one (mean Z {z:.2f})"
                _log(f"{measure} pattern of {dept}: {n.get(dept, 0):,} reported claims, own triangle weighed "
                     f"{z:.2%} on average against the pooled one")
            elif mode != "credibility" and n.get(dept, 0) >= mode:
                out[measure][dept] = reported_share(own, col, last_q)
                source[measure][dept] = "the department's own triangle"
            else:
                out[measure][dept] = pooled
                source[measure][dept] = "the pooled other-lines triangle"
    return out, source


def _expected_share(p: pd.DataFrame, share: dict[str, pd.Series], last_q: pd.Period) -> np.ndarray:
    """Premium-weighted share of each policy's claims expected to be recorded by the valuation quarter."""
    eff, exp = p["POLICY_EFFECTIVE_DATE"], p["POLICY_EXPIRY_DATE"]
    term = (exp - eff).dt.days.clip(lower=1).to_numpy(dtype=float)
    q0 = eff.dt.to_period("Q")
    total = np.zeros(len(p))
    for k in range(10):                                       # a cover of up to two years spans at most 9 quarters
        q = q0 + k
        start = q.dt.start_time
        end = (q + 1).dt.start_time
        days = ((np.minimum(exp, end) - np.maximum(eff, start)).dt.days).clip(lower=0).to_numpy(dtype=float)
        if not days.any():
            break
        s = np.ones(len(p))
        for dept, idx in p.groupby("DEPARTMENT").indices.items():
            sh = share.get(dept, share["__pooled__"])
            qq = q.iloc[idx]
            v = sh.reindex(qq.to_numpy()).to_numpy(dtype=float)
            v = np.where(qq.to_numpy() < sh.index.min(), 1.0, v)          # older than the triangle: complete
            s[idx] = np.where(np.asarray([x > last_q for x in qq]), 0.0, np.minimum(1.0, np.nan_to_num(v, nan=1.0)))
        total += days / term * s
    return total


def develop(p: pd.DataFrame, c: pd.DataFrame, policies: bool = False):
    """Ultimate claims and counts per KEY for the kept policies `p` (with ZONE) and kept claims `c` (with ZONE).
    Columns: PREMIUM, RECORDED, RECORDED_TO_VAL, ULTIMATE, COUNT, ULTIMATE_COUNT, SHARE_COST, ELR, BASIS.
    policies=True also returns `p` with each policy's still-to-come claims and count (IBNR, IBNR_COUNT: premium x
    its class's expected rate x the share of its cover not yet recorded), for monthly views (step 22)."""
    cutoff, cur = current_year()
    # basis_premium.py (2026-12-16): the expected rates are per riyal of FULL premium on both bases, so the claims
    # still to come do not depend on how premium is shown. PREMIUM in the result stays the basis's.
    import basis_premium
    shown, shown_pol = p.groupby(KEY)["TOTAL_PREMIUM"].sum(), p["TOTAL_PREMIUM"]
    changed = basis_premium.active() and not basis_premium.is_full_view() and "COMMISSION" in p
    if changed:
        p = p.assign(TOTAL_PREMIUM=p["TOTAL_PREMIUM"] + p["COMMISSION"].fillna(0.0))

    def shown_premium(o: pd.DataFrame) -> pd.DataFrame:
        if changed:
            o["PREMIUM"] = pd.MultiIndex.from_frame(o[KEY]).map(shown).to_numpy()
            o["PREMIUM"] = o["PREMIUM"].fillna(0.0)
        return o
    rec = c.groupby(KEY).agg(RECORDED=("INCURRED", "sum"), COUNT=("CLM_NO", "size"))
    out = p.groupby(KEY).agg(PREMIUM=("TOTAL_PREMIUM", "sum")).join(rec, how="outer").fillna(0.0)
    last_q = valuation_quarter(cutoff)
    shares, source = _shares(last_q) if available() else (None, None)
    if shares is None or any(shares[m]["__pooled__"] is None for m in shares):
        if shares is not None:
            _log("no class's triangle reconciles with its claims: not developed")
        out["RECORDED_TO_VAL"], out["ULTIMATE"], out["ULTIMATE_COUNT"] = out["RECORDED"], out["RECORDED"], out["COUNT"]
        out["SHARE_COST"], out["ELR"], out["BASIS"] = 1.0, np.nan, "incurred to date, not developed (no triangles)"
        out = shown_premium(out.reset_index())
        return (out, p.assign(IBNR=0.0, IBNR_COUNT=0.0, TOTAL_PREMIUM=shown_pol)) if policies else out
    p = p.copy()
    for m in ("COST", "COUNT"):
        p[f"SHARE_{m}"] = _expected_share(p, shares[m], last_q) * p["TOTAL_PREMIUM"]
    out = out.join(p.groupby(KEY)[["SHARE_COST", "SHARE_COUNT"]].sum())
    prem = out["PREMIUM"].replace(0, np.nan)
    out["SHARE_COST"] = (out["SHARE_COST"] / prem).fillna(1.0).clip(0, 1)
    out["SHARE_COUNT"] = (out["SHARE_COUNT"] / prem).fillna(1.0).clip(0, 1)
    acc_q = c["ACC_DATE"].dt.to_period("Q")
    to_val = acc_q.isna() | (acc_q <= last_q)
    rv = c[to_val].groupby(KEY).agg(RECORDED_TO_VAL=("INCURRED", "sum"), COUNT_TO_VAL=("CLM_NO", "size"))
    out = out.join(rv).fillna({"RECORDED_TO_VAL": 0.0, "COUNT_TO_VAL": 0.0}).reset_index()

    # Expected loss ratio (and claims per riyal) by Cape Cod, in two credibility steps so a class is not judged by
    # its department's other classes when its own history says otherwise: the class's latest CAPE_COD_YEARS years,
    # blended toward all its usable years, blended toward its department (credibility on the claim count)
    out["USED_C"], out["USED_N"] = out["PREMIUM"] * out["SHARE_COST"], out["PREMIUM"] * out["SHARE_COUNT"]
    cls_key = ["DEPARTMENT", "CLASS_DESC"]
    # K from the data: each class's rate relative to its department's, policy year by policy year
    hist = out[out["POLICY_YEAR"] <= cur].groupby(cls_key + ["POLICY_YEAR"]).agg(
        R=("RECORDED_TO_VAL", "sum"), N=("COUNT_TO_VAL", "sum"), UC=("USED_C", "sum"), UN=("USED_N", "sum")).reset_index()
    hist["LR"], hist["CR"] = hist["R"] / hist["UC"].replace(0, np.nan), hist["N"] / hist["UN"].replace(0, np.nan)
    k = {"LR": cred.k_by_group(hist, cls_key, "POLICY_YEAR", "LR", "UC", "DEPARTMENT"),
         "CR": cred.k_by_group(hist, cls_key, "POLICY_YEAR", "CR", "UN", "DEPARTMENT")}
    _log(cred.describe_by("credibility of the expected loss ratio", k["LR"], "of premium used") + "; "
         + cred.describe_by("claims per riyal", k["CR"], "of premium used"))

    def rates(df: pd.DataFrame, by: list) -> pd.DataFrame:
        g = df.groupby(by).agg(R=("RECORDED_TO_VAL", "sum"), N=("COUNT_TO_VAL", "sum"), UC=("USED_C", "sum"),
                               UN=("USED_N", "sum"))
        dep = g.index.get_level_values("DEPARTMENT")
        return g.assign(LR=g["R"] / g["UC"].replace(0, np.nan), CR=g["N"] / g["UN"].replace(0, np.nan),
                        Z_LR=cred.weight_by(g["UC"], dep, k["LR"]), Z_CR=cred.weight_by(g["UN"], dep, k["CR"]))

    def blend(own: pd.DataFrame, complement: pd.DataFrame) -> pd.DataFrame:
        b = pd.DataFrame(index=own.index)
        for r in ("LR", "CR"):
            b[r] = own[f"Z_{r}"] * own[r].fillna(complement[r]) + (1 - own[f"Z_{r}"]) * complement[r]
        return b

    dept = rates(out, ["DEPARTMENT"])
    long = rates(out, cls_key)
    long_c = blend(long, dept.reindex(long.index.get_level_values("DEPARTMENT")).set_index(long.index))
    # window per department: how many latest years predict the next year's loss ratio best (pipeline/windows.py)
    n_dep = {}
    for dep, g in hist.groupby("DEPARTMENT"):
        y = g.groupby("POLICY_YEAR")[["R", "UC"]].sum().sort_index()
        n_dep[dep], tab = windows.choose(y["R"] / y["UC"].replace(0, np.nan), y["UC"], fixed=CAPE_COD_YEARS)
        _log(windows.describe(f"Cape Cod window, {dep}", n_dep[dep], tab))
    first = out["DEPARTMENT"].map(n_dep).fillna(CAPE_COD_YEARS).rsub(cur + 1)
    recent = rates(out[(out["POLICY_YEAR"] >= first) & (out["POLICY_YEAR"] <= cur)], cls_key).reindex(long.index)
    recent[["Z_LR", "Z_CR"]] = recent[["Z_LR", "Z_CR"]].fillna(0.0)
    final = blend(recent, long_c)
    out = out.join(final.rename(columns={"LR": "ELR", "CR": "ECR"}), on=cls_key)
    out["ELR"], out["ECR"] = out["ELR"].fillna(0.0), out["ECR"].fillna(0.0)
    out["ULTIMATE"] = np.maximum(out["RECORDED"], out["RECORDED_TO_VAL"] + out["PREMIUM"] * out["ELR"] * (1 - out["SHARE_COST"]))
    out["ULTIMATE_COUNT"] = np.maximum(out["COUNT"], out["COUNT_TO_VAL"] + out["PREMIUM"] * out["ECR"] * (1 - out["SHARE_COUNT"]))
    out["BASIS"] = ("developed to ultimate (Bornhuetter-Ferguson, Cape Cod; cost pattern from "
                    + out["DEPARTMENT"].map(source["COST"]).fillna("the pooled other-lines triangle") + ")")
    y = out.groupby("POLICY_YEAR")[["PREMIUM", "RECORDED", "ULTIMATE"]].sum()
    _log(f"valuation {last_q}: " + ", ".join(f"{yr} {r.RECORDED / 1e6:,.1f}M -> {r.ULTIMATE / 1e6:,.1f}M"
                                             for yr, r in y.loc[cur - 3:cur].iterrows()))
    out = out.drop(columns=["USED_C", "USED_N"])
    out = shown_premium(out)
    if not policies:
        return out
    rate = out.groupby(cls_key)[["ELR", "ECR"]].first()
    p = p.join(rate, on=cls_key).fillna({"ELR": 0.0, "ECR": 0.0})
    prem = p["TOTAL_PREMIUM"]
    for m, r, col in (("COST", "ELR", "IBNR"), ("COUNT", "ECR", "IBNR_COUNT")):
        share = (p[f"SHARE_{m}"] / prem.where(prem > 0)).fillna(1.0).clip(0, 1)
        p[col] = np.where(prem > 0, prem * p[r] * (1 - share), 0.0)
    p["TOTAL_PREMIUM"] = shown_pol
    return out, p.drop(columns=["SHARE_COST", "SHARE_COUNT", "ELR", "ECR"])




MIN_CAP_CLAIMS = 50            # fewer claims: a class's tested claims error says nothing (step 22)
