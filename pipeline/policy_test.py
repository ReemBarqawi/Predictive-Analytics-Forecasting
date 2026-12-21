"""
pipeline/policy_test.py
=======================
The policy-level out-of-time test (plan H2), shared by step 04 (motor's GLM choices) and pipeline/book_method.py
(which method prices each book). Moved out of 04_backtest.py on 2026-12-21, unchanged.

Pricing takes each segment's level from experience (step 09 for motor, step 21 for the other lines); a policy model
only decides how that level is shared between the segment's policies. So the test gives every model the segment's
actual total and scores how it shares it out, policy by policy, against the flat split: by `weight` alone (motor:
car-years in the window; other lines: premium earned in the window, the loss-ratio rater's own assumption).

  error      the model's deviance over the flat split's, claim counts (Poisson) and cost (Tweedie) averaged;
             below 1 = the model shares each segment's claims out better than the flat split
  strength   the model's relativities raised to a, 0 to 1 (0 = the flat split, 1 = as fitted), plan H4
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Method constants: the horizon tested and the number of lift bands.
POLICY_TEST_HORIZON = "12m"
LIFT_BANDS = 10
# The Tweedie power of the cost deviance: from the data (tweedie_power, set by step 04 for motor, by book_method for
# each other-lines book); 1.5 only when no severity GLM could be fitted
TWEEDIE_POWER = 1.5


def tweedie_power(sev: dict | None) -> float:
    """The Tweedie power of the book's claims cost, from its severity GLM: a compound Poisson-Gamma with Gamma shape
    alpha (= 1 / the fit's dispersion) has power p = (alpha + 2) / (alpha + 1), between 1 (a Poisson count) and 2
    (pure Gamma). `sev`: a step 04 severity bundle ({"result": statsmodels GLM result}); None -> 1.5."""
    if not sev:
        return 1.5
    alpha = 1.0 / float(sev["result"].scale)
    return float((alpha + 2.0) / (alpha + 1.0)) if np.isfinite(alpha) and alpha > 0 else 1.5
# Plan H4: relativity strengths tested (prediction = segment level x relativity ** strength)
STRENGTHS = tuple(round(a, 2) for a in np.arange(0.0, 1.01, 0.1))
SEGMENT = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC"]


def _poisson_dev(y: np.ndarray, mu: np.ndarray) -> float:
    mu = np.maximum(mu, 1e-12)
    term = np.where(y > 0, y * np.log(np.where(y > 0, y, 1.0) / mu), 0.0)
    return float(2.0 * np.sum(term - (y - mu)))


def _tweedie_dev(y: np.ndarray, mu: np.ndarray, p: float | None = None) -> float:
    p = TWEEDIE_POWER if p is None else p                   # read at call time: step 04 sets it from the data
    mu = np.maximum(mu, 1e-12)
    return float(2.0 * np.sum(y ** (2 - p) / ((1 - p) * (2 - p)) - y * mu ** (1 - p) / (1 - p)
                              + mu ** (2 - p) / (2 - p)))


def _gini(rate: np.ndarray, expo: np.ndarray, actual: np.ndarray) -> float:
    """Exposure-weighted Gini: policies from lowest to highest predicted rate, share of actual cost
    against share of exposure. 0 = no better than random; larger = better separation."""
    order = np.argsort(rate, kind="stable")
    x = np.concatenate([[0.0], np.cumsum(expo[order]) / expo.sum()])
    y = np.concatenate([[0.0], np.cumsum(actual[order]) / max(actual.sum(), 1e-12)])
    return float(1.0 - 2.0 * np.trapezoid(y, x))


def _lift(rate: np.ndarray, expo: np.ndarray, actual: np.ndarray) -> float:
    """Actual cost per unit of exposure of the highest-rated band over the lowest (bands of equal exposure)."""
    order = np.argsort(rate, kind="stable")
    band = np.minimum((np.cumsum(expo[order]) / expo.sum() * LIFT_BANDS).astype(int), LIFT_BANDS - 1)
    e, a = np.bincount(band, expo[order], LIFT_BANDS), np.bincount(band, actual[order], LIFT_BANDS)
    lo, hi = a[0] / e[0] if e[0] > 0 else np.nan, a[-1] / e[-1] if e[-1] > 0 else np.nan
    return float(hi / lo) if lo and lo > 0 else np.nan


def policy_test(pred: pd.DataFrame, claims: pd.DataFrame, T: pd.Timestamp, T_end: pd.Timestamp,
                weight: str = "CAR_YEARS_IN_WINDOW", power: float | None = None) -> dict:
    """One cut-off of the test. `pred`: one row per policy in force in (T, T_end] with POLICY_NO, POLICY_YEAR, the
    segment keys, predicted_count, predicted_cost and `weight` (the flat split). `claims`: CLM_NO, POLICY_NO,
    POLICY_YEAR, ACC_DATE, ULTIMATE_CLAIM. Returns the deviance ratios, Gini and lift of both, and the error at every
    strength."""
    w = claims[(claims["ACC_DATE"] > T) & (claims["ACC_DATE"] <= T_end)]
    act = w.groupby(["POLICY_NO", "POLICY_YEAR"]).agg(N=("CLM_NO", "size"), COST=("ULTIMATE_CLAIM", "sum"))
    m = pred.merge(act.reset_index(), on=["POLICY_NO", "POLICY_YEAR"], how="left").fillna({"N": 0, "COST": 0})
    seg = m.groupby(SEGMENT, dropna=False).ngroup().to_numpy()
    e = m[weight].to_numpy(dtype=float)

    def share(weights: np.ndarray, total: np.ndarray) -> np.ndarray:
        """Each segment's actual total, shared out in proportion to `weights`."""
        wsum, tsum = np.bincount(seg, weights), np.bincount(seg, total)
        return weights * np.divide(tsum, wsum, out=np.zeros_like(tsum), where=wsum > 0)[seg]

    out = {"cutoff_date": T, "policies": len(m), "claims": int(m["N"].sum())}
    strength = {a: 0.0 for a in STRENGTHS}
    cost_dev = lambda y, mu: _tweedie_dev(y, mu, power)
    for target, col, pred_col, dev in (("count", "N", "predicted_count", _poisson_dev),
                                       ("cost", "COST", "predicted_cost", cost_dev)):
        y = m[col].to_numpy(dtype=float)
        rate = m[pred_col].to_numpy(dtype=float) / np.maximum(e, 1e-12)
        model, base = share(m[pred_col].to_numpy(dtype=float), y), share(e, y)
        base_dev = max(dev(y, base), 1e-12)
        out[f"{target}_deviance_ratio"] = dev(y, model) / base_dev
        for a in STRENGTHS:
            strength[a] += dev(y, share(e * np.maximum(rate, 1e-12) ** a, y)) / base_dev / 2
        if target == "cost":
            rate_m, rate_b = model / np.maximum(e, 1e-12), base / np.maximum(e, 1e-12)
            out.update(gini_glm=_gini(rate_m, e, y), gini_segment=_gini(rate_b, e, y),
                       lift_glm=_lift(rate_m, e, y), lift_segment=_lift(rate_b, e, y))
    out["error"] = (out["count_deviance_ratio"] + out["cost_deviance_ratio"]) / 2
    out.update({f"error_strength_{a:.2f}": v for a, v in strength.items()})
    return out


def strength_columns(t: pd.DataFrame) -> dict[float, np.ndarray]:
    return {a: t[f"error_strength_{a:.2f}"].to_numpy() for a in STRENGTHS if f"error_strength_{a:.2f}" in t}


def choose_strength(t: pd.DataFrame) -> tuple[float, pd.DataFrame, dict]:
    """Plan H4: how strongly the model's relativities apply. Strength 1 (as fitted) is kept unless another strength
    beats it, cut-off by cut-off, by more than the standard error of the difference. Returns (chosen, table, facts)."""
    errs = strength_columns(t)
    mean = {a: e.mean() for a, e in errs.items()}
    best = min(mean, key=mean.get)
    d = errs[1.0] - errs[best]
    se = d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else np.inf
    chosen = best if d.mean() > se else 1.0
    table = pd.DataFrame({"STRENGTH": list(mean), "ERROR": list(mean.values()),
                          "STD_ERROR": [e.std(ddof=1) / np.sqrt(len(e)) for e in errs.values()],
                          "N_CUTOFFS": len(t), "CHOSEN": [a == chosen for a in mean]})
    return chosen, table, {"mean": mean, "best": best, "gain": d.mean(), "se": se}
