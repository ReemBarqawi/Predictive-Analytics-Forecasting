"""
pipeline/large_claims.py
========================
The one definition of a large claim, for pages and prices, all lines ([large_claims] in config.toml).

  cap        a quantile of the line's own claims with a cost, from EARLIER accident years only (the last
             window_years; 0 = all), so a claim never sets its own cap and later claims never change it. The quantile
             is lowered when too few claims would lie above it (min_above), never under min_quantile; a line that
             still has too few takes its parent's cap (all motor / its department), and without that has no cap.
             The first years, with no history, take the first cap the data allows
  excess     the recorded part of a claim above its cap; still to come is left as reserving estimates it
  spread     the removed part comes back as a rolling charge: each year's rate is the line's excess over its premium
             in the spread_years up to that year, blended with its parent's rate by credibility measured from the data
             (thin lines lean on their parent). A setting replaces the rate. Over the years a line's charge is close
             to, not exactly, what it removes; share_check reports both
  share      a line's year whose share removed is unusual for that line = it depends on a few claims (LARGE_DEPENDENT):
             above the line's usual share (its other years, by recorded claims) by more than 2 SE of a new year,
             the product's 2 SE rule. A line with fewer than MIN_OTHER_YEARS other years is not measured (no flag).
             warn_share = a number instead sets one fixed share for every line
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from settings import S

DEFAULTS = {"motor_quantile": 0.995, "lines_quantile": 0.99, "min_quantile": 0.90, "min_above": 5,
            "motor_window_years": 5, "lines_window_years": 0, "spread_years": 5, "spread": {},
            "warn_share": "data", "open_years": 3, "quantile": {}, "allowance": {}}


MIN_OTHER_YEARS = 3      # method constant: other years needed to measure a line's usual share and its spread


def cfg() -> dict:
    return {**DEFAULTS, **S.config.get("large_claims", {})}


def _quantile(x: np.ndarray, base: float, min_q: float, min_above: int) -> float:
    n = len(x)
    if n == 0:
        return np.nan
    q = min(base, 1 - min_above / n)
    return float(np.quantile(x, q)) if q >= min_q else np.nan


def _caps_by_year(amount: pd.Series, year: pd.Series, base: float, window: int, c: dict, years) -> pd.Series:
    a, y = amount.to_numpy(), year.to_numpy()
    pos = a > 0
    return pd.Series({t: _quantile(a[pos & (y < t) & (y >= (t - window if window else y.min()))], base,
                                   c["min_quantile"], c["min_above"]) for t in years}, dtype=float)


def claim_caps(amount: pd.Series, line: pd.Series, parent: pd.Series, year: pd.Series, base: float,
               window: int) -> pd.Series:
    """Cap of every claim (aligned to amount; NaN = no cap). line and parent are labels, year the accident year."""
    c = cfg()
    caps = pd.Series(np.nan, index=amount.index)
    if not len(amount):
        return caps
    years = range(int(year.min()), int(year.max()) + 1)
    for par, ip in parent.groupby(parent).groups.items():
        pc = _caps_by_year(amount[ip], year[ip], c["quantile"].get(par, base), window, c, years)
        for ln, il in line[ip].groupby(line[ip]).groups.items():
            own = _caps_by_year(amount[il], year[il], c["quantile"].get(ln, base), window, c, years)
            caps[il] = year[il].map(own.combine_first(pc).bfill())
    return caps


def motor_caps(cl: pd.DataFrame) -> pd.Series:
    """Per claim, per product (class / policy type); needs COB_DESC, POLICY_TYPE_DESC, ACC_DATE, ULTIMATE_CLAIM."""
    c = cfg()
    line = cl["COB_DESC"].astype(str) + " / " + cl["POLICY_TYPE_DESC"].astype(str)
    return claim_caps(cl["ULTIMATE_CLAIM"], line, pd.Series("Motor", index=cl.index), cl["ACC_DATE"].dt.year,
                      c["motor_quantile"], int(c["motor_window_years"]))


def line_caps(cl: pd.DataFrame) -> pd.Series:
    """Per claim of the other lines, per class; needs DEPARTMENT, CLASS_DESC, ACC_DATE, POLICY_YEAR, INCURRED."""
    c = cfg()
    year = cl["ACC_DATE"].dt.year.fillna(cl["POLICY_YEAR"]).astype(int)
    return claim_caps(cl["INCURRED"], cl["CLASS_DESC"], cl["DEPARTMENT"], year, c["lines_quantile"],
                      int(c["lines_window_years"]))


def above(amount: pd.Series, caps: pd.Series) -> pd.Series:
    """The part of each amount above its cap (0 where there is no cap)."""
    return (amount - caps).clip(lower=0.0).fillna(0.0)


def spread(d: pd.DataFrame, line: str, cur: int, parent: str | None = None, complement: str = "parent") -> pd.DataFrame:
    """SPREAD and RATE of every line x policy year in d (one row each: line, POLICY_YEAR, EXPOSED = premium run off,
    EXCESS, PAID when the paid part of EXCESS is known, and the `parent` column: all motor / the department).

    Rolling: a year's rate is the line's excess over its premium in the spread_years up to and including that year
    (0 = every year so far), so each year carries the same kind of long-run charge, no year is rewritten by a later
    claim, and there is no jump at a period's edge. Credibility: that own rate is blended with the parent's (the
    credibility-weighted mean of its lines' rates over the same years), Z = premium in the window / (premium + K), K measured from the data (credibility.py: how far the
    lines' yearly excess rates differ inside their parent beyond chance). A thin line leans on its parent; K too
    noisy to measure or no real difference: the complement alone. No parent: the own rate.
    complement "parent" (motor: products are alike) or "long_run" (other lines, user 2026-12-21: Fire is not
    Liabilities): the line's own rate over all its years up to that year, the rule pricing uses (21_lines_pricing.py);
    the parent's only when the line has no premium before. Z is still measured inside the parent. A setting (allowance)
    replaces the rate. Totals over the years no longer equal what was removed exactly: what the line charges is
    reported next to it (share_check: SPREAD against EXCESS).
    PAID_SPREAD is the paid part of SPREAD, at the window's paid share."""
    import credibility as credmod
    c, out = cfg(), d.copy()
    out["RATE"] = out["SPREAD"] = out["PAID_SPREAD"] = 0.0
    out["OWN_RATE"] = out["PARENT_RATE"] = out["SPREAD_Z"] = np.nan
    out["PAID"] = out["PAID"] if "PAID" in out else 0.0
    out["SPREAD_SOURCE"] = ""
    par = out[parent] if parent else pd.Series("", index=out.index)
    out["_PAR"] = par.astype(str)
    hist = out[out["POLICY_YEAR"] <= cur].assign(XR=lambda x: x["EXCESS"] / x["EXPOSED"].where(x["EXPOSED"] > 0))
    hist = hist[hist["EXPOSED"] > 0]
    k = (credmod.k_by_group(hist, [line], "POLICY_YEAR", "XR", "EXPOSED", "_PAR") if parent and len(hist)
         else pd.Series(dtype=float))
    yearly = out.groupby(["_PAR", line, "POLICY_YEAR"])[["EXPOSED", "EXCESS", "PAID"]].sum()
    pyear = out.groupby(["_PAR", "POLICY_YEAR"])[["EXPOSED", "EXCESS", "PAID"]].sum()
    rows = []                                                 # pass 1: each row's own window and its Z
    for (pa, ln), g in out.groupby(["_PAR", line]):
        n = int(c["spread"].get(ln, c["spread_years"]))
        own_y, par_y = yearly.loc[(pa, ln)], pyear.loc[pa]
        for i, r in g.iterrows():
            t = r["POLICY_YEAR"]
            lo = t - n + 1 if n else -np.inf
            o = own_y[(own_y.index >= lo) & (own_y.index <= t)].sum()
            q = par_y[(par_y.index >= lo) & (par_y.index <= t)].sum()
            z = (float(credmod.weight(o["EXPOSED"], k.get(pa, np.nan))) if parent else 1.0) if o["EXPOSED"] > 0 else np.nan
            rows.append({"i": i, "PA": pa, "T": t, "LN": ln, "SET": ln in c["allowance"], "OE": o["EXPOSED"],
                         "OX": o["EXCESS"], "OP": o["PAID"], "QE": q["EXPOSED"], "QX": q["EXCESS"], "QP": q["PAID"],
                         "Y0": int(max(lo, own_y.index.min())), "Z": z, "L0": int(own_y.index.min()),
                         "LE": own_y.loc[own_y.index <= t, "EXPOSED"].sum(), "LX": own_y.loc[own_y.index <= t, "EXCESS"].sum(),
                         "LP": own_y.loc[own_y.index <= t, "PAID"].sum(),
                         "OWN": o["EXCESS"] / o["EXPOSED"] if o["EXPOSED"] > 0 else np.nan})
    w = pd.DataFrame(rows)
    # the complement: Buhlmann-Straub's credibility-weighted mean of the parent's lines in the same year, so the
    # blend moves charge between lines without adding any (sum of premium x blended rate = sum of their excess);
    # when no line has any weight (K inf or too noisy) the lines do not differ: the parent's pooled rate
    ok = w[~w["SET"] & w["Z"].notna()]
    zs = ok.assign(ZO=ok["Z"] * ok["OWN"]).groupby(["PA", "T"])[["ZO", "Z"]].sum()
    mu = (zs["ZO"] / zs["Z"].where(zs["Z"] > 0)).rename("MU")
    w = w.join(mu, on=["PA", "T"])
    w["MU"] = w["MU"].fillna(w["QX"] / w["QE"].where(w["QE"] > 0))
    for r in w.itertuples():
        e = max(out.at[r.i, "EXPOSED"], 0.0)
        if r.SET:
            rate, src, ps = float(c["allowance"][r.LN]), "setting", (r.OP / r.OX if r.OX > 0 else 0.0)
            out.loc[r.i, ["RATE", "SPREAD", "PAID_SPREAD", "SPREAD_SOURCE"]] = [rate, rate * e, rate * e * min(ps, 1.0), src]
            continue
        if not r.OE > 0:                                      # no premium to spread over: stays in its year
            out.loc[r.i, ["SPREAD", "PAID_SPREAD", "SPREAD_SOURCE"]] = [out.at[r.i, "EXCESS"], out.at[r.i, "PAID"],
                                                                         "no premium: own year"]
            continue
        long_run = complement == "long_run" and r.LE > 0
        if long_run:
            prt, cx, cp, with_ = r.LX / r.LE, r.LX, r.LP, f"its own {r.L0}-{int(r.T)}"
        else:
            prt = r.MU if parent and np.isfinite(r.MU) else r.OWN
            cx, cp, with_ = r.QX, r.QP, r.PA
        rate = r.Z * r.OWN + (1 - r.Z) * prt
        x, xp = r.Z * r.OX + (1 - r.Z) * cx, r.Z * r.OP + (1 - r.Z) * cp
        ps = xp / x if x > 0 else 0.0
        src = f"own {r.Y0}-{int(r.T)}" + (f", Z {r.Z:.2f} with {with_}" if parent else "")
        out.loc[r.i, ["RATE", "SPREAD", "PAID_SPREAD", "OWN_RATE", "PARENT_RATE", "SPREAD_Z", "SPREAD_SOURCE"]] = [
            rate, rate * e, rate * e * min(ps, 1.0), r.OWN, prt, r.Z, src]
    if "PAID" not in d:
        out = out.drop(columns="PAID")
    return out.drop(columns="_PAR")


def claim_list(c: pd.DataFrame, amount: str, line: pd.Series, caps: pd.Series, cutoff, sum_insured=None) -> pd.DataFrame:
    """Every claim above its cap with what is paid, open and to check: over the sum insured (where it is known), or
    still open open_years after the accident."""
    x = above(c[amount], caps)
    o = c[x > 0]
    out = pd.DataFrame({"LINE": line[o.index], "CLM_NO": o["CLM_NO"], "POLICY_YEAR": o["POLICY_YEAR"], "ACC_DATE": o["ACC_DATE"],
                        "AMOUNT": o[amount], "PAID": o["TOTAL_PAID"].fillna(0.0), "CAP": caps[o.index], "EXCESS": x[o.index]})
    out["OPEN"] = (out["AMOUNT"] - out["PAID"]).clip(lower=0.0)
    out["YEARS_SINCE"] = (pd.Timestamp(cutoff) - out["ACC_DATE"]).dt.days / 365.25
    si = sum_insured[o.index] if sum_insured is not None else pd.Series(np.nan, index=o.index)
    out["SUM_INSURED"] = si
    is_open = out["OPEN"] > 0
    out["STATUS"] = np.select([~is_open, out["YEARS_SINCE"] > cfg()["open_years"], out["PAID"] <= 0],
                              ["Paid", "Open, old", "Open, nothing paid"], "Open, part paid")
    out["CHECK"] = np.select([si.gt(0) & (out["AMOUNT"] > si), out["STATUS"] == "Open, old"],
                             ["over the sum insured", "open too long"], "")
    return out.sort_values("EXCESS", ascending=False)


def _unusual(o: pd.DataFrame) -> pd.DataFrame:
    """USUAL and LIMIT of every line x year from the line's other years (NaN when too few to measure)."""
    out = pd.DataFrame({"USUAL": np.nan, "LIMIT": np.nan}, index=o.index)
    ok = o[o["SHARE"].notna()]
    for _, g in ok.groupby("LINE"):
        for i in g.index:
            x = g.drop(i)
            n = len(x)
            if n < MIN_OTHER_YEARS:
                continue
            usual = x["EXCESS"].sum() / x["RECORDED"].sum()
            sd = np.sqrt(np.average((x["SHARE"] - usual) ** 2, weights=x["RECORDED"]))
            out.loc[i] = [usual, usual + 2 * sd * np.sqrt(1 + 1 / n)]
    return out


def share_check(d: pd.DataFrame, line: str) -> pd.DataFrame:
    """Share of each line x year's recorded claims left out; OVER_LIMIT when it is unusual for the line (or above a
    fixed warn_share). A warning, never hidden."""
    cols = [c for c in ("RECORDED", "EXCESS", "SPREAD") if c in d]
    o = d.groupby([line, "POLICY_YEAR"], as_index=False)[cols].sum().rename(columns={line: "LINE"})
    o["SHARE"] = o["EXCESS"] / o["RECORDED"].where(o["RECORDED"] > 0)
    w = cfg()["warn_share"]
    if w == "data":
        o = o.join(_unusual(o))
    else:
        o["USUAL"], o["LIMIT"] = np.nan, float(w)
    o["OVER_LIMIT"] = o["SHARE"] > o["LIMIT"]
    return o
