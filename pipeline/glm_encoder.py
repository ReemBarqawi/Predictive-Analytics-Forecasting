"""
pipeline/glm_encoder.py
=======================
The one encoder for the pricing GLMs (plan H10): steps 02 (refit), 03 (pure premium) and 04 (backtest) all
use it, so a model is always scored on the columns it was trained on.

  Levels     every value is read as text, in fitting and in scoring alike ("1" and 1 are the same level);
             missing -> "Unknown"
  Rare       a level with fewer than RARE_THRESHOLD rows in the training data -> "Other"
  Thin       (2026-12-02) when the fit is given each row's claims, a level with fewer than MIN_LEVEL_CLAIMS claims
             gets no factor of its own: it prices as the reference level. A level with few policies and no
             claim otherwise gets a factor near zero and prices a later book at nothing (price model review:
             brokers at the 2022 cut-offs, a coefficient of -21.7)
  Columns    one-hot; the reference (no column) is the level with the most training rows, ties to the first
             in text order (plan H4: relativities read against the commonest level, not an alphabetical
             one; an unpenalised GLM predicts the same either way). A column identical to an earlier one is
             dropped (factors that are all "Unknown" on the same policies give identical columns and a GLM
             cannot separate them: its coefficients run to +-1e11)
  Interactions  (plan H4) for a pair of factors, one column per pair of their non-reference levels (the
             product of the two columns), kept when at least `threshold` training rows have it
  Scoring    the saved levels and columns are applied as they are: an unseen level is "Other", a missing
             training column is 0, an extra one is dropped

encoder_meta = {"category_maps": {factor: {"kept": [levels], "threshold": n, "reference": level,
"as_reference": [thin levels]}},
"interactions": [[a, b], ...], "columns": [...]}, stored with each model (02_glm_refit.save_model). Models saved
before: their levels are read as text too, and their columns (first level dropped) are applied as saved.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

RARE_THRESHOLD = 30     # method constant
MIN_LEVEL_CLAIMS = 30   # method constant (the same count as the rare rule, in claims)
SEP = " x "             # interaction column name: "<column a> x <column b>"


def _text(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(values as text, missing mask)."""
    missing = series.isna()
    return series.astype(object).where(~missing, "").map(str), missing


def _levels(series: pd.Series, kept: set, as_reference: list | None = None, reference=None) -> pd.Series:
    text, missing = _text(series)
    out = text.where(text.isin(kept), "Other").mask(missing, "Unknown")
    if as_reference:
        out = out.where(~out.isin(set(as_reference)), reference)
    return out


def _drop_duplicate_columns(X: pd.DataFrame) -> pd.DataFrame:
    seen, keep = set(), []
    for c in X.columns:
        key = (int(X[c].sum()), int(pd.util.hash_array(X[c].to_numpy()).sum()))
        if key not in seen:
            seen.add(key)
            keep.append(c)
    return X[keep]


def _dummies(coded: pd.DataFrame, cols: list[str], meta: dict) -> tuple[pd.DataFrame, dict]:
    """Each factor's columns without its reference level, in `cols` order; and which columns are whose.
    A factor without a saved reference (a model saved before) keeps all its columns here; the saved column
    list then leaves out the level it dropped."""
    parts, columns_of = [], {}
    for c in cols:
        d = pd.get_dummies(coded[c], prefix=c, prefix_sep="_", dtype=int)
        ref = meta["category_maps"][c].get("reference")
        d = d.drop(columns=[f"{c}_{ref}"], errors="ignore") if ref is not None else d
        parts.append(d)
        columns_of[c] = d.columns.tolist()
    return pd.concat(parts, axis=1), columns_of


def _interact(X: pd.DataFrame, pair: list[str], columns_of: dict) -> pd.DataFrame:
    """Products of factor a's and factor b's columns (both already without their reference)."""
    a, b = pair
    return pd.DataFrame({f"{ca}{SEP}{cb}": X[ca] * X[cb] for ca in columns_of[a] for cb in columns_of[b]},
                        index=X.index, dtype=int)


def levels_mode() -> str:
    """[pricing] glm_levels: "counts" (the RARE_THRESHOLD / MIN_LEVEL_CLAIMS rules) or "data" (2026-12-17 trial: a
    level keeps its own column when it has at least one claim, and shrink() weighs each factor by its own noise)."""
    try:
        from settings import S
        return str(S.config.get("pricing", {}).get("glm_levels", "counts"))
    except Exception:
        return "counts"


def fit(df: pd.DataFrame, feature_cols: list[str], threshold: int = RARE_THRESHOLD,
        interactions: list | None = None, claims=None,
        min_claims: int = MIN_LEVEL_CLAIMS) -> tuple[pd.DataFrame, dict]:
    """Learn the levels and columns from the training rows; returns (design matrix, encoder_meta).
    interactions: pairs of factors in feature_cols (plan H4). claims: each row's claim count (frequency) or 1 per
    row (severity); a level with fewer than min_claims of them prices as the reference level."""
    meta = {"category_maps": {}, "interactions": [list(p) for p in (interactions or [])], "columns": []}
    data = levels_mode() == "data"
    if data:
        # no row or claim count is typed: a level with a claim is estimable and keeps its column (shrink() then
        # weighs it); a level with none has nothing to estimate from, so it goes to "Other" / the reference
        meta["levels"] = "data"
        threshold, min_claims = 1, 1
    w = None if claims is None else pd.Series(pd.Series(claims).to_numpy(), index=df.index)
    coded = {}
    for col in feature_cols:
        text, missing = _text(df[col])
        counts = (text.mask(missing, "Unknown").value_counts() if not (data and w is not None)
                  else w.groupby(text.mask(missing, "Unknown")).sum())
        kept = counts[counts >= threshold].index.tolist()
        coded[col] = _levels(df[col], set(kept))
        rows = coded[col].value_counts()
        reference = sorted(rows[rows == rows.max()].index)[0]
        thin = []
        if claims is not None:
            n = pd.Series(pd.Series(claims).to_numpy(), index=df.index).groupby(coded[col]).sum()
            thin = sorted(str(k) for k, v in n.items() if v < min_claims and k != reference)
            if thin:
                coded[col] = coded[col].where(~coded[col].isin(set(thin)), reference)
        meta["category_maps"][col] = {"kept": kept, "threshold": threshold, "reference": reference,
                                      "as_reference": thin}
    X, columns_of = _dummies(pd.DataFrame(coded, index=df.index), feature_cols, meta)
    for pair in meta["interactions"]:
        cross = _interact(X, pair, columns_of)
        size = cross.mul(w, axis=0).sum() if (data and w is not None) else cross.sum()
        X = pd.concat([X, cross.loc[:, size >= threshold]], axis=1)
    X = _drop_duplicate_columns(X)
    meta["columns"] = X.columns.tolist()
    return X, meta


def shrink(result, meta: dict, X_const: pd.DataFrame, y, offset=None) -> dict:
    """2026-12-17 trial ([pricing] glm_levels = "data"): each fitted factor is weighed by how well the data measures
    it, the credibility rule inside the GLM (empirical Bayes). Per factor (and per interaction pair) the spread of
    its true level effects is tau2 = mean(coefficient^2) - mean(standard error^2), floored at 0; each level keeps
    Z = tau2 / (tau2 + its standard error^2) of its coefficient, the rest goes to the reference level. A factor with
    one column takes the tau2 of all main-effect columns together. The intercept is then reset so the fitted total
    equals the observed total (the GLM's own balance). Changes result.params in place; returns what it did."""
    if meta.get("levels") != "data":
        return {}
    b, se = result.params.copy(), result.bse
    cols = [c for c in b.index if c != "const"]
    groups = {}
    for c in cols:
        owner = lambda part: next((f for f in meta["category_maps"] if part.startswith(f + "_")), "other")
        key = " x ".join(owner(part) for part in c.split(SEP))
        groups.setdefault(key, []).append(c)

    def tau2(cs):
        return max(float(np.mean(b[cs] ** 2) - np.mean(se[cs] ** 2)), 0.0)

    main = [c for c in cols if SEP not in c]
    pooled = tau2(main) if main else 0.0
    info = {}
    for g, cs in groups.items():
        t = tau2(cs) if len(cs) > 1 else pooled
        z = t / (t + se[cs] ** 2)
        b[cs] = b[cs] * z.fillna(0.0)
        info[g] = {"tau2": t, "mean_z": float(z.mean())}
    eta = X_const[b.index].to_numpy() @ b.to_numpy() + (0 if offset is None else np.asarray(offset))
    b["const"] += np.log(float(np.sum(y)) / float(np.exp(eta).sum()))
    result.params = b
    meta["shrinkage"] = info
    return info


def transform(df: pd.DataFrame, meta: dict) -> pd.DataFrame:
    """Apply saved levels and columns to new rows: the design matrix in the training column order."""
    cols = list(meta["category_maps"].keys())
    maps = meta["category_maps"]
    coded = pd.DataFrame({c: _levels(df[c], {str(k) for k in maps[c]["kept"]}, maps[c].get("as_reference"),
                                     maps[c].get("reference")) for c in cols}, index=df.index)
    X, columns_of = _dummies(coded, cols, meta)
    if meta.get("interactions"):
        X = pd.concat([X] + [_interact(X, p, columns_of) for p in meta["interactions"]], axis=1)
    return X.reindex(columns=meta["columns"], fill_value=0)
