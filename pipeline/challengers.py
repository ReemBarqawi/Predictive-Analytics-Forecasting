"""
pipeline/challengers.py
=======================
Plan H4: two challengers to the pricing GLM, scored by step 04's policy-level test (H2) on the same cut-offs
as the GLM. They do not price: a challenger that wins is reported, and wiring it into steps 02 / 03 is a
separate change.

  glum      the same GLM (same encoder columns, interactions included) with a ridge penalty, its strength
            chosen by K-fold cross-validation on the cut-off's own training rows. A thin level is pulled
            toward the reference (the commonest level) instead of swinging on a few claims.
  lightgbm  gradient-boosted trees on the raw rating factors (categorical), Poisson for claim counts with
            log car-years as the offset, Gamma for the cost of a claim; the number of trees by early
            stopping on a random share of the training rows. Finds interactions by itself.

Each fit returns a bundle {"kind", "model", ...}; predict_count / predict_severity score new rows with it.
The method constants below are the challengers' settings, not company settings.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import glm_encoder

KINDS = ("glum", "lightgbm")

# glum: ridge (l1_ratio 0), alphas tried by cross-validation
GLUM_N_ALPHAS = 8
GLUM_MIN_ALPHA_RATIO = 1e-4
GLUM_CV_FOLDS = 3
# lightgbm: shallow trees, large leaves (insurance data are noisy), early stopping on a validation share
LGB_PARAMS = {"learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 500, "feature_fraction": 0.9,
              "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 1.0, "verbose": -1, "seed": 20261117}
LGB_SEVERITY_MIN_LEAF = 100
LGB_MAX_ROUNDS = 1000
LGB_EARLY_STOP = 50
LGB_VALID_SHARE = 0.2
SEED = 20261117


def _categories(df: pd.DataFrame, features: list[str], levels: dict | None = None) -> tuple[pd.DataFrame, dict]:
    """Rating factors as pandas categories with fixed levels (an unseen level becomes missing)."""
    out, levels = pd.DataFrame(index=df.index), dict(levels or {})
    for c in features:
        text = df[c].astype(str)
        if c not in levels:
            levels[c] = sorted(text.unique())
        out[c] = pd.Categorical(text, categories=levels[c])
    return out, levels


def _lgb_fit(X: pd.DataFrame, y: np.ndarray, objective: str, init: np.ndarray | None, min_leaf: int):
    import lightgbm as lgb
    rng = np.random.default_rng(SEED)
    valid = rng.random(len(X)) < LGB_VALID_SHARE
    params = dict(LGB_PARAMS, objective=objective, min_data_in_leaf=min_leaf)
    def ds(mask, ref=None):
        return lgb.Dataset(X[mask], y[mask], init_score=None if init is None else init[mask],
                           categorical_feature=list(X.columns), reference=ref, free_raw_data=False)
    train = ds(~valid)
    booster = lgb.train(params, train, num_boost_round=LGB_MAX_ROUNDS, valid_sets=[ds(valid, train)],
                        callbacks=[lgb.early_stopping(LGB_EARLY_STOP, verbose=False)])
    return booster


def fit_frequency(kind: str, df: pd.DataFrame, features: list[str], interactions: list, y: np.ndarray,
                  car_years: np.ndarray) -> dict:
    offset = np.log(car_years)
    if kind == "glum":
        from glum import GeneralizedLinearRegressorCV
        X, meta = glm_encoder.fit(df, features, interactions=interactions)
        m = GeneralizedLinearRegressorCV(family="poisson", l1_ratio=0.0, n_alphas=GLUM_N_ALPHAS,
                                         min_alpha_ratio=GLUM_MIN_ALPHA_RATIO, cv=GLUM_CV_FOLDS)
        m.fit(X.astype(float), y, offset=offset)
        return {"kind": kind, "model": m, "encoder_meta": meta}
    if kind == "lightgbm":
        X, levels = _categories(df, features)
        return {"kind": kind, "model": _lgb_fit(X, y, "poisson", offset, LGB_PARAMS["min_data_in_leaf"]),
                "levels": levels}
    raise ValueError(kind)


def fit_severity(kind: str, df: pd.DataFrame, features: list[str], interactions: list, y: np.ndarray) -> dict:
    if kind == "glum":
        from glum import GeneralizedLinearRegressorCV
        X, meta = glm_encoder.fit(df, features, interactions=interactions)
        m = GeneralizedLinearRegressorCV(family="gamma", l1_ratio=0.0, n_alphas=GLUM_N_ALPHAS,
                                         min_alpha_ratio=GLUM_MIN_ALPHA_RATIO, cv=GLUM_CV_FOLDS)
        m.fit(X.astype(float), y)
        return {"kind": kind, "model": m, "encoder_meta": meta}
    if kind == "lightgbm":
        X, levels = _categories(df, features)
        return {"kind": kind, "model": _lgb_fit(X, y, "gamma", None, LGB_SEVERITY_MIN_LEAF), "levels": levels}
    raise ValueError(kind)


def predict_count(bundle: dict, df: pd.DataFrame, features: list[str], car_years: np.ndarray) -> np.ndarray:
    offset = np.log(car_years)
    if bundle["kind"] == "glum":
        X = glm_encoder.transform(df, bundle["encoder_meta"]).astype(float)
        return bundle["model"].predict(X, offset=offset)
    X, _ = _categories(df, features, bundle["levels"])
    return np.exp(bundle["model"].predict(X, raw_score=True) + offset)


def predict_severity(bundle: dict, df: pd.DataFrame, features: list[str]) -> np.ndarray:
    if bundle["kind"] == "glum":
        X = glm_encoder.transform(df, bundle["encoder_meta"]).astype(float)
        return bundle["model"].predict(X)
    X, _ = _categories(df, features, bundle["levels"])
    return bundle["model"].predict(X)


def describe(bundle: dict) -> str:
    if bundle["kind"] == "glum":
        return f"alpha {bundle['model'].alpha_:.3g}"
    return f"{bundle['model'].best_iteration} trees"
