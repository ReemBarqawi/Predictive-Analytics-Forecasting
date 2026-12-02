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


def fit(df: pd.DataFrame, feature_cols: list[str], threshold: int = RARE_THRESHOLD,
        interactions: list | None = None, claims=None,
        min_claims: int = MIN_LEVEL_CLAIMS) -> tuple[pd.DataFrame, dict]:
    """Learn the levels and columns from the training rows; returns (design matrix, encoder_meta).
    interactions: pairs of factors in feature_cols (plan H4). claims: each row's claim count (frequency) or 1 per
    row (severity); a level with fewer than min_claims of them prices as the reference level."""
    meta = {"category_maps": {}, "interactions": [list(p) for p in (interactions or [])], "columns": []}
    coded = {}
    for col in feature_cols:
        text, missing = _text(df[col])
        counts = text.mask(missing, "Unknown").value_counts()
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
        X = pd.concat([X, cross.loc[:, cross.sum() >= threshold]], axis=1)
    X = _drop_duplicate_columns(X)
    meta["columns"] = X.columns.tolist()
    return X, meta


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
