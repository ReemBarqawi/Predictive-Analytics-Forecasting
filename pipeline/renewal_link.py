"""
pipeline/renewal_link.py
========================
One renewal rule for motor, used by step 17 (renewal rates), premium_drivers (the Forecast page's renewals /
new business split) and so step 09 (P1-26, gap 1).

Manager's definition (2026-12-01): a renewal is the same policy renewed; a customer insuring a new car is new
business. The policy number changes at renewal (2023 Direct -> Broker move) and the previous-policy field is about
1% filled, so the link is built from what the data has:

  Same car      the same VEHICLE_ID (hashed chassis) insured again from RENEW_BEFORE_DAYS before to
                RENEW_AFTER_DAYS after its cover ends
  Same owner    the customer's age (sql/vehicles.sql DRIVER_AGE, from the customer's birth date) moves by
                OWNER_AGE_STEP years between the two covers; a different age means the car was sold and the
                new owner is new business. Unknown age on either side: counted as the same owner
  Per policy    a policy renews when any of its cars renews with the same owner (a fleet is one policy, not
                one renewal per car); a policy is a renewal when any of its cars continues a cover of the
                same owner. Counted in policies, as the optimizer prices policies

Measured 2026-12-09 (Oracle, 3.39M vehicle-policies): 93.4% of same-car links keep the owner's age step
(0-2 years), 6.6% change owner; 4,109 fleet policies hold 212,951 cars.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from settings import S

# The window is the company's definition of a renewal ([business] renewal_early_days / renewal_late_days, APEX
# later): the data cannot settle it (2026-12-21: the gap between a car's covers peaks at 0 days and fades smoothly
# to about a year, with no break between a late renewal and a customer who came back).
_BUSINESS = S.config.get("business", {})
RENEW_BEFORE_DAYS = int(_BUSINESS.get("renewal_early_days", 30))
RENEW_AFTER_DAYS = int(_BUSINESS.get("renewal_late_days", 60))
# Whole-year ages taken at each cover start, about a year apart: the same person is 0, 1 or 2 years older.
OWNER_AGE_STEP = (0, 2)

KEY = ["POLICY_NO", "POLICY_YEAR"]


def vehicle_links(v: pd.DataFrame) -> pd.DataFrame:
    """Each vehicle-policy with NEXT_RENEWED (the same car and owner insured again inside the window) and
    PREV_RENEWAL (this cover continues the same car and owner's previous one). Without DRIVER_AGE (other lines'
    client link) the owner check is skipped: the link key already is the client."""
    v = v.sort_values(["VEHICLE_ID", "COVER_START", "POLICY_YEAR"]).copy()
    g = v.groupby("VEHICLE_ID")
    gap_next = (g["COVER_START"].shift(-1) - v["COVER_END"]).dt.days
    gap_prev = (v["COVER_START"] - g["COVER_END"].shift(1)).dt.days
    same_next = same_prev = pd.Series(True, index=v.index)
    if "DRIVER_AGE" in v:
        age = pd.to_numeric(v["DRIVER_AGE"], errors="coerce")
        lo, hi = OWNER_AGE_STEP
        ga = age.groupby(v["VEHICLE_ID"])
        step_next = ga.shift(-1) - age
        step_prev = age - ga.shift(1)
        same_next = step_next.isna() | step_next.between(lo, hi)
        same_prev = step_prev.isna() | step_prev.between(lo, hi)
    v["NEXT_RENEWED"] = (gap_next.between(-RENEW_BEFORE_DAYS, RENEW_AFTER_DAYS) & same_next).astype(int)
    v["PREV_RENEWAL"] = (gap_prev.between(-RENEW_BEFORE_DAYS, RENEW_AFTER_DAYS) & same_prev).astype(int)
    return v


def policy_renewals(v: pd.DataFrame) -> pd.DataFrame:
    """One row per policy (POLICY_NO x POLICY_YEAR): RENEWED (any car renewed, same owner), IS_RENEWAL (any car
    continues the same owner's cover), CARS, COVER_START / COVER_END (earliest / latest), GROSS_PREMIUM."""
    v = vehicle_links(v)
    return (v.groupby(KEY, as_index=False)
             .agg(RENEWED=("NEXT_RENEWED", "max"), IS_RENEWAL=("PREV_RENEWAL", "max"), CARS=("VEHICLE_ID", "size"),
                  COVER_START=("COVER_START", "min"), COVER_END=("COVER_END", "max"),
                  GROSS_PREMIUM=("GROSS_PREMIUM", "sum")))
