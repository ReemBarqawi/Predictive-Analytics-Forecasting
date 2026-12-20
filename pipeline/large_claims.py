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
  spread     the removed part comes back: what a line removes over a period (spread_years) is charged to the same line
             over the same period by premium, so a line's total never improves. A setting replaces the rate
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


def spread(d: pd.DataFrame, line: str, cur: int) -> pd.DataFrame:
    """SPREAD and RATE of every line x policy year in d (one row each: line, POLICY_YEAR, EXPOSED = premium run off,
    EXCESS, and PAID when the paid part of EXCESS is known): what the line removes over a period is charged back to the same line over the same period, by premium, so
    removing never makes a line better in total. Periods of spread_years end at cur (years after it join the newest).
    PAID_SPREAD is the paid part of SPREAD, at the period's paid share."""
    c, out = cfg(), d.copy()
    out["RATE"] = out["SPREAD"] = out["PAID_SPREAD"] = 0.0
    paid = out["PAID"] if "PAID" in out else out["RATE"]
    out["SPREAD_SOURCE"] = ""
    for ln, g in out.groupby(line):
        n = int(c["spread"].get(ln, c["spread_years"]))
        back = (cur - g["POLICY_YEAR"]).clip(lower=0)
        for _, b in g.groupby(back // n if n else back * 0):
            p, x = b["EXPOSED"].clip(lower=0.0), b["EXCESS"].sum()
            ps = paid[b.index].sum() / x if x > 0 else 0.0
            if ln in c["allowance"]:
                rate, src = float(c["allowance"][ln]), "setting"
            elif p.sum() > 0:
                rate, src = x / p.sum(), f"own {b['POLICY_YEAR'].min()}-{b['POLICY_YEAR'].max()}"
            else:                                             # no premium to spread over: stays in its year
                out.loc[b.index, "SPREAD"], out.loc[b.index, "PAID_SPREAD"] = b["EXCESS"], paid[b.index]
                out.loc[b.index, "SPREAD_SOURCE"] = "no premium: own year"
                continue
            out.loc[b.index, "RATE"], out.loc[b.index, "SPREAD"] = rate, rate * p
            out.loc[b.index, "PAID_SPREAD"] = rate * p * ps
            out.loc[b.index, "SPREAD_SOURCE"] = src
    return out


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
