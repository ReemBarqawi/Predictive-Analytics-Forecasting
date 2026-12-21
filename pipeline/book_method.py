"""
pipeline/book_method.py
=======================
Which method prices each book (docs/PRICING_METHOD_TEST.md, 2026-12-21): a GLM that splits each segment's claims
between its policies, or the flat split (motor: by car-years; other lines: by premium, the loss-ratio rater's own
assumption). Both take the segment's level from experience; the test is only about the split inside a segment.

  Books       motor ("Motor") and each other-lines department (step 24's BOOK)
  Test        the policy-level test (pipeline/policy_test.py) on the latest WINDOW_TEST_CUTOFFS quarter-end cut-offs
              with 12 months of actuals: at each, the book's GLMs are fitted on what was known then and their split is
              scored against the flat split. Motor's comes from step 04's own backtest; the other lines' from here
  Rule        GLM when its error, at the strength the test chooses, is below 1 (the flat split) by more than its
              standard error across the cut-offs, with no cut-off whose fit failed; flat otherwise. No claim or policy
              count is typed: a thin book's errors are noisy and the GLM cannot clear its standard error
  Override    [pricing] method = { <book> = "auto" | "glm" | "flat" } in config.toml; a book left out is "auto"
  Record      <facts>/fact_book_method.csv, one row per book (written by step 04)

The other lines' GLM (the same encoder and families as motor's, pipeline/glm_encoder.py):
  rows        the policies and claims step 20 kept (21_lines_pricing.kept()), claims on the policy they matched
  exposure    years of cover run to the cut-off, each accident quarter weighted by the department's reported share
              (lines_development), as motor's car-years (pipeline/exposure.py with one "car" per policy)
  claims      count: every kept claim; cost: incurred capped as the pages cap it (large_claims.line_caps)
  factors     settings.GENERAL_RATING_FACTORS; the sum-insured band is the department's own quantile band
              (SI_BANDS bands), since motor's SAR bands mean nothing for a fire or cargo risk
  window      all history to the cut-off (the lines are thin; motor's window test needs thousands of claims)
  premium     full premium (commission added back on the loss basis), so the verdict is the same on both bases
"""
from __future__ import annotations

import importlib

import numpy as np
import pandas as pd
import statsmodels.api as sm

import exposure
import glm_encoder
import policy_test as ptest
from settings import S, GENERAL_RATING_FACTORS, data_cutoff

RECORD = "fact_book_method.csv"
MOTOR = "Motor"
FEATURES = list(GENERAL_RATING_FACTORS)
KEY = ["POLICY_NO", "POLICY_YEAR"]
SEG = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC"]
DAY = pd.Timedelta(1, unit="D")
# Method constants, as step 04: cut-offs are quarter-ends over the last BACKTEST_YEARS, scored on the latest
# WINDOW_TEST_CUTOFFS with a full horizon of actuals after them
BACKTEST_YEARS = 5
WINDOW_TEST_CUTOFFS = 6
HORIZON_DAYS = 365
SI_BANDS = 5            # method constant: quantile bands of each department's own sum insured
# Method constant: IRLS iterations. The lines' claims are very spread out (Gamma shape ~0.1-0.3) and the fits converge
# slowly: at the default 100 most severity fits stopped short, at 1,000 they converge (checked 2026-12-21)
MAX_ITER = 1000


def _log(m: str) -> None:
    print(f"[book method] {m}", flush=True)


# =========================================================================
# Settings and the rule
# =========================================================================
def configured(book: str) -> str:
    """[pricing] method: "auto" (the test decides), "glm" or "flat" for this book."""
    v = str(S.config.get("pricing", {}).get("method", {}).get(book, "auto")).lower()
    if v not in ("auto", "glm", "flat"):
        raise SystemExit(f'[pricing] method for {book} = "{v}": use "auto", "glm" or "flat"')
    return v


def verdict(book: str, t: pd.DataFrame, planned: int, claims: int, note: str = "") -> dict:
    """The rule on one book's policy-test cut-offs `t` (policy_test rows; `planned` cut-offs were attempted)."""
    row = {"BOOK": book, "N_CUTOFFS": len(t), "FAILED_CUTOFFS": planned - len(t), "CLAIMS": claims,
           "STRENGTH": np.nan, "ERROR": np.nan, "STD_ERROR": np.nan, "GINI": np.nan, "GINI_FLAT": np.nan}
    if len(t) >= 2:
        a, _, _ = ptest.choose_strength(t)
        e = t[f"error_strength_{a:.2f}"].to_numpy(dtype=float)
        d = 1.0 - e
        se = d.std(ddof=1) / np.sqrt(len(d))
        row.update(STRENGTH=a, ERROR=float(e.mean()), STD_ERROR=float(se),
                   GINI=float(t["gini_glm"].mean()), GINI_FLAT=float(t["gini_segment"].mean()))
        ok = row["FAILED_CUTOFFS"] == 0 and np.isfinite(d).all()
        test = "glm" if ok and d.mean() > se else "flat"
        why = (f"GLM split beats the flat split: error {e.mean():.4f} ±{se:.4f} at strength {a:.1f}" if test == "glm"
               else f"GLM fit failed on {row['FAILED_CUTOFFS']} of {planned} cut-offs" if not ok
               else f"GLM split not better than the flat split by more than its standard error "
                    f"({e.mean():.4f} ±{se:.4f} at strength {a:.1f})")
    else:
        test, why = "flat", note or f"GLM could be fitted on {len(t)} of {planned} cut-offs: nothing to test"
    setting = configured(book)
    row["TEST_RESULT"] = test
    row["METHOD"] = test if setting == "auto" else setting
    row["SET_BY"] = "test" if setting == "auto" else "config.toml [pricing] method"
    row["REASON"] = why
    if row["METHOD"] == "glm" and not np.isfinite(row["STRENGTH"]):
        row["STRENGTH"] = 1.0                    # forced GLM without a test: as fitted
    if row["METHOD"] == "flat":
        row["STRENGTH"] = 0.0
    _log(f"{book}: {row['METHOD'].upper()} ({row['SET_BY']}): {why}")
    return row


def write(rows: list[dict]) -> pd.DataFrame:
    cols = ["BOOK", "METHOD", "TEST_RESULT", "SET_BY", "STRENGTH", "ERROR", "STD_ERROR", "N_CUTOFFS", "FAILED_CUTOFFS",
            "CLAIMS", "GINI", "GINI_FLAT", "TWEEDIE_POWER", "REASON"]
    out = pd.DataFrame(rows).reindex(columns=cols)
    out.to_csv(S.facts_dir / RECORD, index=False, encoding="utf-8")
    return out


def chosen(book: str) -> tuple[str, float]:
    """(method, strength) step 04 recorded for a book; ("flat", 0) when it was not tested."""
    path = S.facts_dir / RECORD
    if not path.exists():
        return "flat", 0.0
    r = pd.read_csv(path)
    r = r[r["BOOK"] == book]
    if r.empty:
        return "flat", 0.0
    return str(r["METHOD"].iloc[0]), float(r["STRENGTH"].iloc[0])


def cutoffs(end: pd.Timestamp) -> list[pd.Timestamp]:
    """The latest WINDOW_TEST_CUTOFFS quarter-ends of the last BACKTEST_YEARS with a full horizon after them."""
    ts = pd.date_range(end - pd.DateOffset(years=BACKTEST_YEARS), end, freq="QE")
    return [T for T in ts if T + pd.Timedelta(HORIZON_DAYS, unit="D") <= end][-WINDOW_TEST_CUTOFFS:]


# =========================================================================
# The other lines' data
# =========================================================================
def full_premium(p: pd.DataFrame) -> pd.Series:
    """Premium before commission on both bases (as lines_development.develop)."""
    import basis_premium
    if basis_premium.active() and not basis_premium.is_full_view() and "COMMISSION" in p:
        return p["TOTAL_PREMIUM"] + p["COMMISSION"].fillna(0.0)
    return p["TOTAL_PREMIUM"]


def si_band(p: pd.DataFrame) -> pd.Series:
    """Each department's own quantile band of sum insured; none or zero -> "Unknown"."""
    out = pd.Series("Unknown", index=p.index, dtype=object)
    for _, idx in p.groupby("DEPARTMENT").groups.items():
        si = p.loc[idx, "SUM_INSURED"]
        pos = si[si > 0]
        if pos.nunique() < 2:
            continue
        bands = pd.qcut(pos, SI_BANDS, duplicates="drop")
        k = bands.cat.codes + 1
        out.loc[pos.index] = "Q" + k.astype(str)
    return out


def prepare(p: pd.DataFrame, c: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Kept policies and claims (21_lines_pricing.kept()) in the GLM's layout."""
    from large_claims import above, line_caps
    p = p.copy()
    p["CARS"] = 1.0                                        # exposure.earned_car_years: years of cover
    p["SUM_INSURED_BAND"] = si_band(p)
    p["FULL_PREMIUM"] = full_premium(p)
    c = c.dropna(subset=["ACC_DATE"]).copy()
    caps = line_caps(c)
    c["ULTIMATE_CLAIM"] = c["INCURRED"] - above(c["INCURRED"], caps)       # capped as the pages
    c = c.drop(columns=["POLICY_NO"]).rename(columns={"MATCHED_POLICY_NO": "POLICY_NO"})
    c = c.dropna(subset=["POLICY_NO"])
    return p, c[["CLM_NO", "POLICY_NO", "POLICY_YEAR", "DEPARTMENT", "ACC_DATE", "ULTIMATE_CLAIM"]]


def lines_data() -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """The other lines' kept policies and claims, prepared; None without step 20's output."""
    if not (S.facts_dir / "fact_line_policy.parquet").exists():
        return None
    p, c = importlib.import_module("21_lines_pricing").kept()
    return prepare(p, c)


def count_shares() -> dict:
    """Reported share of claim counts by accident quarter, per department (lines_development); {} without triangles."""
    import lines_development as ld
    from development import valuation_quarter
    if not ld.available():
        return {}
    shares, _ = ld._shares(valuation_quarter(data_cutoff()))
    return shares["COUNT"]


def dept_shares(shares: dict, dept: str) -> pd.Series:
    s = shares.get(dept, shares.get("__pooled__")) if shares else None
    return s if s is not None else pd.Series(dtype=float)


# =========================================================================
# The other lines' GLM
# =========================================================================
def _independent(X: pd.DataFrame, enc: dict) -> pd.DataFrame:
    """Drops columns that are linear combinations of others (with the intercept), in column order: the other lines'
    factors nest (a policy type belongs to one class, so its columns add up to the class's) and a GLM cannot separate
    them. QR with column pivoting; the saved column list loses them too, so scoring matches."""
    from scipy.linalg import qr
    A = np.column_stack([np.ones(len(X)), X.to_numpy(dtype=float)])
    _, R, piv = qr(A, mode="economic", pivoting=True)
    d = np.abs(np.diag(R))
    rank = int((d > d.max() * max(A.shape) * np.finfo(float).eps).sum())
    keep = sorted(i - 1 for i in piv[:rank] if i > 0)
    cols = [X.columns[i] for i in keep]
    enc["columns"] = cols
    return X[cols]


def fit(pol: pd.DataFrame, clm: pd.DataFrame, end: pd.Timestamp, shares: pd.Series) -> tuple[dict, dict]:
    """Frequency (Poisson, offset log exposure) and severity (Gamma) GLMs on what was known before `end`.
    Raises when a fit cannot be made or does not converge."""
    tr = pol[pol["POLICY_EFFECTIVE_DATE"] < end].copy()
    tr["EXPO"] = exposure.earned_car_years(tr, end, shares)
    tr = tr[tr["EXPO"] > 0]
    cl = clm[clm["ACC_DATE"] < end]
    tr = tr.join(cl.groupby(KEY).size().rename("N"), on=KEY).fillna({"N": 0})
    if tr["N"].sum() < 1:
        raise ValueError("no claims")
    X, enc = glm_encoder.fit(tr, FEATURES, claims=tr["N"])
    X = _independent(X, enc)
    Xc = sm.add_constant(X, has_constant="add")
    off = np.log(tr["EXPO"].to_numpy())
    fr = sm.GLM(tr["N"], Xc, family=sm.families.Poisson(), offset=off).fit(maxiter=MAX_ITER)
    glm_encoder.shrink(fr, enc, Xc, tr["N"], off)
    sv = cl[cl["ULTIMATE_CLAIM"] > 0].merge(tr[KEY + FEATURES], on=KEY, how="inner")
    if len(sv) < 2:
        raise ValueError("fewer than 2 claims with a cost")
    X2, enc2 = glm_encoder.fit(sv, FEATURES, claims=np.ones(len(sv)))
    X2 = _independent(X2, enc2)
    X2c = sm.add_constant(X2, has_constant="add")
    sr = sm.GLM(sv["ULTIMATE_CLAIM"], X2c, family=sm.families.Gamma(link=sm.families.links.Log())).fit(maxiter=MAX_ITER)
    glm_encoder.shrink(sr, enc2, X2c, sv["ULTIMATE_CLAIM"])
    for name, r in (("frequency", fr), ("severity", sr)):
        if not np.isfinite(np.asarray(r.params)).all() or not getattr(r, "converged", True):
            raise ValueError(f"{name} fit did not converge")
    fr.remove_data()
    sr.remove_data()
    return {"result": fr, "encoder_meta": enc}, {"result": sr, "encoder_meta": enc2}


def predict(pol: pd.DataFrame, freq: dict, sev: dict, expo: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Expected claim count and cost of each policy over `expo` years of exposure."""
    Xf = sm.add_constant(glm_encoder.transform(pol, freq["encoder_meta"]), has_constant="add")
    Xs = sm.add_constant(glm_encoder.transform(pol, sev["encoder_meta"]), has_constant="add")
    rate = np.asarray(freq["result"].predict(Xf, offset=np.zeros(len(Xf))), dtype=float)
    count = rate * expo
    return count, count * np.asarray(sev["result"].predict(Xs), dtype=float)


def test_book(dept: str, pol: pd.DataFrame, clm: pd.DataFrame, shares: pd.Series, end: pd.Timestamp) -> dict:
    """The rule for one other-lines department."""
    pol = pol[pol["DEPARTMENT"] == dept]
    clm = clm[clm["DEPARTMENT"] == dept]
    if clm.empty:
        return verdict(dept, pd.DataFrame(), 0, 0, "no claims in the extract: nothing to fit")
    cuts = cutoffs(end)
    try:                                                   # the Tweedie power from the book's own severity
        _, sev_last = fit(pol, clm, cuts[-1] + DAY, shares)
        power = ptest.tweedie_power(sev_last)
    except Exception:
        power = None
    rows = []
    for T in cuts:
        try:
            freq, sev = fit(pol, clm, T + DAY, shares)
        except Exception as ex:
            _log(f"  {dept} {T.date()}: fit failed ({ex})")
            continue
        T_end = T + pd.Timedelta(HORIZON_DAYS, unit="D")
        act = pol[(pol["POLICY_EFFECTIVE_DATE"] <= T_end) & (pol["POLICY_EXPIRY_DATE"] > T)
                  & (pol["FULL_PREMIUM"] > 0)].copy()
        expo = exposure.earned_car_years(act, T_end + DAY, shares, start=T + DAY)
        act, expo = act[expo > 0], expo[expo > 0]
        if act.empty:
            continue
        term = ((act["POLICY_EXPIRY_DATE"] - act["POLICY_EFFECTIVE_DATE"]) / DAY).clip(lower=1) / 365.25
        count, cost = predict(act, freq, sev, expo)
        pred = act[KEY + SEG].assign(predicted_count=count, predicted_cost=cost,
                                     FLAT=(act["FULL_PREMIUM"] / term).to_numpy() * expo)
        rows.append(ptest.policy_test(pred, clm, T, T_end, weight="FLAT", power=power))
    t = pd.DataFrame(rows)
    n = int(clm[clm["ACC_DATE"] > cuts[0]].shape[0]) if cuts else 0
    r = verdict(dept, t, len(cuts), n)
    r["TWEEDIE_POWER"] = power
    return r


def test_lines() -> list[dict]:
    """The rule for every other-lines department in step 20's output; [] when there is none."""
    data = lines_data()
    if data is None:
        _log("no other lines (step 20 has not run or found none)")
        return []
    pol, clm = data
    shares = count_shares()
    end = data_cutoff()
    _log(f"other lines: {len(pol):,} policies, {len(clm):,} matched claims, cut-offs "
         + ", ".join(str(T.date()) for T in cutoffs(end)))
    return [test_book(d, pol, clm, dept_shares(shares, d), end) for d in sorted(pol["DEPARTMENT"].unique())]


def glm_split(b: pd.DataFrame, claims: pd.Series, count: pd.Series, dept: str, strength: float) -> tuple[pd.Series, pd.Series]:
    """Step 24, a book priced by GLM: each segment x policy year keeps its claims and count (the class's credible loss
    ratio x premium) and shares them between its policies by the GLM at the chosen strength instead of by premium."""
    data = lines_data()
    pol, clm = data
    pol, clm = pol[pol["DEPARTMENT"] == dept], clm[clm["DEPARTMENT"] == dept]
    from development import valuation_quarter
    end = valuation_quarter(data_cutoff()).end_time.normalize() + DAY
    shares = dept_shares(count_shares(), dept)
    try:
        freq, sev = fit(pol, clm, end, shares)
    except Exception as ex:                    # the test passed but the fit on all data does not: price it flat
        _log(f"WARNING {dept}: the GLM chosen by the test could not be fitted on all its data ({ex}); "
             "priced flat (claims in proportion to premium) this run")
        return claims, count
    rows = b.index[b["BOOK"] == dept]
    x = b.loc[rows].copy()
    x["SUM_INSURED_BAND"] = pol["SUM_INSURED_BAND"].reindex(x.index).fillna("Unknown")
    years = x["EXPOSURE_YEARS"].clip(lower=1 / 365.25).to_numpy()
    n_pred, c_pred = predict(x, freq, sev, years)
    prem = x["TOTAL_PREMIUM"].clip(lower=0).to_numpy()
    grp = x.groupby(SEG + ["POLICY_YEAR"], dropna=False).ngroup().to_numpy()

    def share(pred: np.ndarray, total: np.ndarray) -> np.ndarray:
        rate = np.divide(pred, prem, out=np.zeros_like(pred), where=prem > 0)
        w = prem * np.maximum(rate, 1e-12) ** strength
        ws, ts = np.bincount(grp, w), np.bincount(grp, total)
        return w * np.divide(ts, ws, out=np.zeros_like(ts), where=ws > 0)[grp]

    new_claims, new_count = claims.copy(), count.copy()
    new_claims.loc[rows] = share(c_pred, claims.loc[rows].to_numpy(dtype=float))
    new_count.loc[rows] = share(n_pred, count.loc[rows].to_numpy(dtype=float))
    _log(f"{dept}: claims shared by the GLM at strength {strength:.1f} inside each segment and year "
         f"(total {claims.loc[rows].sum():,.0f} -> {new_claims.loc[rows].sum():,.0f})")
    return new_claims, new_count


if __name__ == "__main__":
    # Check the other lines alone, without writing anything: python pipeline/book_method.py
    for r in test_lines():
        print(r)
