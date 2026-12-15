"""
credibility.py: one credibility method for every step (2026-12-15), Buhlmann-Straub with K measured from the data.

A unit's own figure is blended with its group's:  blended = Z x own + (1 - Z) x group,  Z = w / (w + K)
w is the unit's weight (premium, or policies for a renewal rate). K = EPV / VHM:
  EPV  how much a unit's figure moves from period to period by chance (process noise)
  VHM  how much units of the same group really differ
Both come from the data, so a company with steady, distinct segments trusts them more, and one whose segments only
look different by chance trusts them less. This replaces the classical standard Z = sqrt(n / 1,082) ([credibility]
full_standard_claims), which assumed one fixed level of noise for every company and line.

Two estimators:
  k_from_periods  ratios observed over several periods (loss ratios by policy year); each period's figure is taken
                  relative to its group's in the same period, so a market-wide good or bad year is not counted as
                  unit noise
  k_binomial      proportions in one period (renewal rates): the chance noise of a proportion is known, p (1 - p)
Results: K finite = the units differ; K = inf = they do not differ beyond noise (Z = 0: take the group's figure);
K = nan = too little data to measure (the caller says so and takes the group's figure).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


# Two confidence levels (user 2026-12-15): "High" when a unit's own experience counts at least as much as its group's
# (Z >= 0.5, the natural midpoint), else "Low" (it leans on its group). Replaces the bands 0.70 / 0.30 and the
# Full / Partial claim and policy counts (30 / 10 claims, 300 / 50 policies).
HIGH = 0.5


def level(z):
    """'High' where Z >= HIGH, else 'Low' (no Z: 'Low')."""
    return np.where(np.nan_to_num(np.asarray(z, dtype=float), nan=0.0) >= HIGH, "High", "Low")


def _cols(*parts) -> list:
    out = []
    for p in parts:
        for c in (p or []):
            if c not in out:
                out.append(c)
    return out


def k_from_periods(obs: pd.DataFrame, unit: list, period: str, x: str, w: str,
                   group: list | None = None, relative: bool = True) -> tuple[float, float, float]:
    """K, EPV, VHM from one row per unit x period: x a ratio (loss ratio, claims per riyal), w its weight.
    `group`: the units are compared inside each group (None = all units together)."""
    d = obs[_cols(unit, group, [period, x, w])].copy()
    d = d[(d[w] > 0) & np.isfinite(d[x])]
    gkey = list(group or [])
    if relative:                       # the period's swing for the whole group taken out
        by = gkey + [period]
        gx = (d[x] * d[w]).groupby([d[c] for c in by]).transform("sum") / d.groupby(by)[w].transform("sum")
        d = d[gx > 0]
        d[x] = d[x] / gx[gx > 0]
    if d.empty:
        return np.nan, np.nan, np.nan
    u = d.groupby(_cols(gkey, unit)).apply(
        lambda g: pd.Series({"m": g[w].sum(), "n": len(g), "xb": np.average(g[x], weights=g[w]),
                             "ss": float((g[w] * (g[x] - np.average(g[x], weights=g[w])) ** 2).sum())}),
        include_groups=False).reset_index()
    dof = float((u["n"] - 1).sum())
    if dof <= 0 or len(u) < 2:
        return np.nan, np.nan, np.nan
    epv = float(u["ss"].sum() / dof)
    num = den = 0.0
    n_free = 0
    for _, g in (u.groupby(gkey) if gkey else [(None, u)]):
        mc = g["m"].sum()
        xc = np.average(g["xb"], weights=g["m"])
        num += float((g["m"] * (g["xb"] - xc) ** 2).sum())
        den += float(mc - (g["m"] ** 2).sum() / mc)
        n_free += len(g) - 1
    if den <= 0 or n_free <= 0:
        return np.nan, epv, np.nan
    vhm = (num - n_free * epv) / den
    return (epv / vhm if vhm > 0 else np.inf), epv, vhm


def k_by_group(obs: pd.DataFrame, unit: list, period: str, x: str, w: str, group: str) -> pd.Series:
    """K measured inside each group on its own (its own chance noise and its own differences), so a group with wild
    years (e.g. Marine Hull) does not drown the real differences inside another (FGA). A group too small to measure
    takes the K of all groups pooled. `group` is one column; returns K per group (index = its values)."""
    pooled = k_from_periods(obs, unit, period, x, w, group=[group])[0]
    out = {}
    for key, g in obs.groupby(group):
        k = k_from_periods(g, unit, period, x, w)[0]
        out[key] = pooled if np.isnan(k) else k
    return pd.Series(out, dtype=float)


def weight_by(w: pd.Series, keys, k: pd.Series) -> pd.Series:
    """Z = w / (w + K) with each row's K from k (indexed by its group); 0 where K is inf or nan."""
    kk = pd.Series(np.asarray(keys, dtype=object), index=w.index).map(k).astype(float)
    z = w / (w + kk)
    return z.where(np.isfinite(kk), 0.0)


def describe_by(name: str, k: pd.Series, unit: str) -> str:
    return f"{name}: " + "; ".join(
        f"{g} " + ("too little data" if np.isnan(v) else "no real difference" if np.isinf(v) else f"K = {v:,.0f} {unit}")
        for g, v in k.items())


def k_binomial(df: pd.DataFrame, n: str, y: str, group: list | None = None) -> tuple[float, float, float]:
    """K (in units of n), EPV, VHM for proportions y / n in one period, one row per unit; the chance noise of a
    proportion is p (1 - p), p = its group's rate."""
    d = df[df[n] > 0]
    num = den = epv_w = tot = 0.0
    n_free = 0
    for _, g in (d.groupby(group) if group else [(None, d)]):
        N = float(g[n].sum())
        if len(g) < 2 or N <= 0:
            continue
        p = float(g[y].sum()) / N
        s2 = p * (1 - p)
        r = g[y] / g[n]
        num += float((g[n] * (r - p) ** 2).sum()) - (len(g) - 1) * s2
        den += N - float((g[n] ** 2).sum()) / N
        epv_w += s2 * N
        tot += N
        n_free += len(g) - 1
    if den <= 0 or n_free <= 0 or tot <= 0:
        return np.nan, np.nan, np.nan
    epv, vhm = epv_w / tot, num / den
    return (epv / vhm if vhm > 0 else np.inf), epv, vhm


def weight(w, k: float):
    """Z = w / (w + K); 0 when K is inf (no real difference) or nan (too little data: take the group's figure)."""
    if not np.isfinite(k):
        return w * 0.0
    return w / (w + k)


def describe(name: str, k: float, unit: str) -> str:
    if np.isnan(k):
        return f"{name}: too little data to measure credibility - every unit takes its group's figure"
    if np.isinf(k):
        return f"{name}: units do not differ beyond chance - every unit takes its group's figure"
    return f"{name}: K = {k:,.0f} {unit} (a unit with this much counts 50% on its own)"
