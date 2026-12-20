"""
windows.py: how many recent periods an estimate averages over: a default the data checks every run (2026-12-17).

Several steps average "the latest N years" (Cape Cod expected loss ratio, month shapes, the new-business relativity,
the other lines' month pattern). A short window follows change; a long one averages out noise. Which is better
depends on the company's data. Each step keeps its documented default N (3 years, 12 quarters), and the data may
overrule it, but only when it clearly can:

  - every candidate n (from the step's minimum up to half the history, and always the default) predicts each scored
    period by the (weighted) average of the n periods before it; all n are scored on the same periods, so a short
    window is not favoured by being tested on more, or easier, years
  - the best n replaces the default only when it beats it by more than 2 standard errors of the period-by-period
    difference (the product's 2 x SE rule, as the trend arrow and "Monitor only"); otherwise the default stays
  - with too little history to score the default on two periods, the default stays (capped at what exists)

So on a company whose data does not clearly favour another window nothing changes, and one whose book has shifted
(or is steadier) gets the window its own history supports; the log says which and why.
[history] windows = "data" runs the check; "fixed" uses the defaults without it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def mode() -> str:
    try:
        from settings import S
        return str(S.config.get("history", {}).get("windows", "fixed"))
    except Exception:
        return "fixed"


def choose(values, weights=None, fixed: int | None = None, min_n: int = 1) -> tuple[int, pd.DataFrame]:
    """Window length (in periods) for averaging `values`, oldest period first.

    values  Series (one figure per period) or DataFrame (a vector per period, e.g. 12 month shares; the error is
            the sum of absolute differences)
    weights per-period weights (premium used, expected claims); None = equal
    fixed   the step's typed number, returned unchanged in "fixed" mode (capped at the periods available)
    min_n   the smallest window the step can use (e.g. 2 when it needs a spread)
    Returns (n, table of candidate errors; empty when nothing was tested)."""
    v = pd.DataFrame(values).astype(float)
    ok = v.notna().all(axis=1)
    w = (pd.Series(1.0, index=v.index) if weights is None else pd.Series(weights, index=v.index).astype(float))
    ok &= w.notna() & (w > 0)
    v, w = v[ok], w[ok]
    t = len(v)
    if mode() != "data" and fixed is not None:
        return max(min(fixed, t), min(min_n, t)), pd.DataFrame()
    default = None if fixed is None else max(fixed, min_n)
    max_n = max(t // 2, default or 0)
    if t - max_n < 2 or max_n <= min_n:            # the longest candidate cannot be scored on two periods
        return (t if default is None else min(default, t)), pd.DataFrame()
    x, wt = v.to_numpy(), w.to_numpy()
    targets = list(range(max_n, t))                # same scored periods for every n
    errs = {}
    for k in range(min_n, max_n + 1):
        e = []
        for i in targets:
            ww = wt[i - k:i]
            f = (x[i - k:i] * ww[:, None]).sum(axis=0) / ww.sum()
            e.append(np.abs(f - x[i]).sum() * wt[i])
        errs[k] = np.asarray(e) / wt[targets].mean()
    tab = pd.DataFrame({"N": list(errs), "ERROR": [e.mean() for e in errs.values()]})
    best = int(tab.loc[tab["ERROR"].idxmin(), "N"])
    if default is None:                            # no default: the longest window within 2 SE of the best
        ok_n = [k for k in errs if (d := errs[k] - errs[best]).mean() <= 2 * d.std(ddof=1) / np.sqrt(len(d))]
        n = max(ok_n)
    else:
        d = errs[default] - errs[best]             # how much worse the default did, period by period
        se = d.std(ddof=1) / np.sqrt(len(d))
        n = best if d.mean() > 2 * se and d.mean() > 0 else default
        tab["GAIN_VS_DEFAULT"] = tab["N"].map(lambda k: float((errs[default] - errs[k]).mean()))
        tab["SE_OF_GAIN"] = tab["N"].map(lambda k: float((errs[default] - errs[k]).std(ddof=1) / np.sqrt(len(targets))))
    tab["DEFAULT"] = tab["N"] == default
    tab["CHOSEN"] = tab["N"] == n
    tab["SCORED_PERIODS"] = len(targets)
    return n, tab


def by_group(df: pd.DataFrame, group: str, period: str, value: str, weight: str, default: int,
             log=None, what: str = "window") -> dict:
    """choose() for each group (e.g. department): its own yearly figures, oldest first, `default` as the default.
    Returns {group: n}; logs each choice when `log` is given."""
    out = {}
    for g, d in df.groupby(group):
        d = d.sort_values(period)
        out[g], tab = choose(d[value].to_numpy(), d[weight].to_numpy(), fixed=default)
        if log:
            log(describe(f"{what}, {g}", out[g], tab))
    return out


def describe(what: str, n: int, tab: pd.DataFrame, unit: str = "years") -> str:
    if tab.empty:
        return f"{what}: {n} {unit}" + (" (default; too little history to test)" if mode() == "data" else " (fixed)")
    b = tab.loc[tab["ERROR"].idxmin()]
    dflt = tab[tab["DEFAULT"]]
    if len(dflt):
        r = dflt.iloc[0]
        if int(r["N"]) == n:
            why = (f"default kept: best {int(b['N'])} beats it by {float(b['GAIN_VS_DEFAULT']):.4g} "
                   f"(± {float(b['SE_OF_GAIN']):.4g}), not more than 2 standard errors")
        else:
            why = (f"data overrules the default {int(r['N'])}: {n} beats it by {float(b['GAIN_VS_DEFAULT']):.4g} "
                   f"(± {float(b['SE_OF_GAIN']):.4g})")
    else:
        why = f"longest window within 2 standard errors of the best ({int(b['N'])})"
    return (f"{what}: {n} {unit} ({why}; tested {int(tab['N'].min())}-{int(tab['N'].max())} "
            f"on {int(tab['SCORED_PERIODS'].iloc[0])} periods)")
