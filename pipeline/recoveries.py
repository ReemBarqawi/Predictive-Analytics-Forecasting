"""
pipeline/recoveries.py
======================
P1-11 (docs/RECOVERIES_PLAN.md), the manager's claims formula on every page (user 2026-12-06):

    Total Claims Amount = Paid + Outstanding + IBNR - Recovery received

[claims] basis in config.toml: "net_of_recovery" (the formula) or "gross" (claims before recovery).
Recovery is the amount received so far on each claim (option A): no estimate of recoveries still to come, so
a year with nothing received yet (the forecast year) is not reduced.

What stays gross, so late recoveries never read as a claims trend: the claim triangles and IBNR (step 14 and
the other lines' development), the large-claim caps, the GLMs and the forecast's training history. The net
figure is taken where results are added up: segment results (05, 21), the pricing book's claims level (09, 24
through 21), the alerts (11, 25) and the report.

A claim's recovery is capped at its own amount (never below 0), so no claim turns negative. 4,358 motor claims
recovered more than their amount (13.89M above it, 2026-12-06): an open DBA question; the gate reports the
capped amount instead of hiding it.
"""
from __future__ import annotations

import pandas as pd

from settings import S

BASES = ("gross", "net_of_recovery")


def basis() -> str:
    """[claims] basis: "net_of_recovery" (default, the manager's formula) or "gross"."""
    value = S.config.get("claims", {}).get("basis", "net_of_recovery")
    if value not in BASES:
        raise SystemExit(f"[claims] basis = '{value}': use {' or '.join(BASES)}")
    return value


def is_net() -> bool:
    return basis() == "net_of_recovery"


def received(claims: pd.DataFrame, amount: str, recovery: str = "RECOVERY_AMT") -> pd.Series:
    """Each claim's recovery received, capped at the claim's own amount (and never below 0); 0 on a gross basis
    or when the extract has no recovery column."""
    if not is_net() or recovery not in claims.columns:
        return pd.Series(0.0, index=claims.index)
    rec = pd.to_numeric(claims[recovery], errors="coerce").fillna(0.0).clip(lower=0.0)
    cap = pd.to_numeric(claims[amount], errors="coerce").fillna(0.0).clip(lower=0.0)
    return rec.clip(upper=cap)


def net(claims: pd.DataFrame, amount: str, recovery: str = "RECOVERY_AMT") -> pd.Series:
    """The claim amount less its recovery received (the amount itself on a gross basis)."""
    return pd.to_numeric(claims[amount], errors="coerce").fillna(0.0) - received(claims, amount, recovery)


def by_key(claims: pd.DataFrame, keys: list[str], amount: str, recovery: str = "RECOVERY_AMT") -> pd.DataFrame:
    """RECOVERY_RECEIVED summed per key (e.g. segment x policy year), and the uncapped amount above the claims
    (RECOVERY_ABOVE_CLAIM) for the gate."""
    rec = received(claims, amount, recovery)
    raw = (pd.to_numeric(claims[recovery], errors="coerce").fillna(0.0).clip(lower=0.0)
           if is_net() and recovery in claims.columns else pd.Series(0.0, index=claims.index))
    out = claims[keys].assign(RECOVERY_RECEIVED=rec, RECOVERY_ABOVE_CLAIM=raw - rec)
    return out.groupby(keys, as_index=False)[["RECOVERY_RECEIVED", "RECOVERY_ABOVE_CLAIM"]].sum()
