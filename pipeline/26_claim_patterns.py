"""
pipeline/26_claim_patterns.py
=============================
Calendar patterns in motor claims, in plain words for the Forecast page's "How the model sees it" (v2 P1-3).
Report only: no model reads it, and it says how claims moved, not why.

Two measures: claims per car on cover (so the book's growth is not a pattern) and cost per claim (claims capped at
the large-claim cap, step 07's rule). Three kinds of pattern, each measured once per year:
  Holiday   its days against the HOLIDAY_BASE_DAYS ordinary days before and after it ([[calendar.holidays]])
  Month     its ordinary days (no holidays) against the 13-month average around it
  Weekday   against the year's average day, holidays left out
Days in [calendar] unusual_periods (a lockdown) are left out everywhere; holidays in them are not measured.
Holidays and months are measured on counts corrected for the weekday.

A pattern HOLDS when it was measured in MIN_YEARS years or more, went the same way in every one of them, is at
least MIN_EFFECT on average, and passes a false-discovery check (FDR) over all the patterns tested in the run.

Output: <facts>/fact_claim_patterns.csv (every pattern tested, with HOLDS). Removed when there is no vehicle file.
"""
from __future__ import annotations

import importlib

import numpy as np
import pandas as pd
from scipy import stats

from settings import S, current_year

# Method constants
MIN_YEARS = 3
MIN_EFFECT = 0.03
FDR = 0.10
HOLIDAY_BASE_DAYS = 28
BASE_SEARCH_DAYS = 70          # how far from a holiday its ordinary days may be
MIN_BASE_DAYS = 14             # on each side
MIN_MONTH_DAYS = 10            # ordinary days for a month to count
WARM_UP_DAYS = 366             # the vehicle file starts empty: cars on cover are complete a year later
MIN_CLAIMS = 100               # in each piece compared
MIN_WINDOW_MONTHS = 11         # of the 13 around a month: a month that is mostly holiday leaves a hole
WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
COLUMNS = ["PATTERN_GROUP", "PATTERN", "SORT", "MEASURE", "EFFECT", "LOWEST", "HIGHEST", "YEARS", "FIRST_YEAR",
           "LAST_YEAR", "SAME_DIRECTION", "P_VALUE", "HOLDS", "TEXT"]


def _log(m: str) -> None:
    print(f"[claim patterns] {m}", flush=True)


def daily(cap: float, claims: pd.DataFrame, cars: pd.DataFrame, last: pd.Timestamp) -> pd.DataFrame:
    """Per day: claims N, capped cost COST and cars on cover CARS."""
    cars = cars[cars["COVER_END"] > cars["COVER_START"]]
    first = cars["COVER_START"].min().normalize() + pd.Timedelta(days=WARM_UP_DAYS)
    days = pd.date_range(first, last, freq="D")
    if not len(days):
        return pd.DataFrame(columns=["N", "COST", "CARS"])
    whole = pd.date_range(cars["COVER_START"].min().normalize(), last, freq="D")
    count = lambda s: s.dt.normalize().value_counts().reindex(whole, fill_value=0)
    d = claims.assign(C=claims["ULTIMATE_CLAIM"].clip(upper=cap)).groupby(claims["ACC_DATE"].dt.normalize()).agg(
        N=("CLM_NO", "nunique"), COST=("C", "sum")).reindex(days, fill_value=0).astype(float)
    d["CARS"] = (count(cars["COVER_START"]) - count(cars["COVER_END"])).cumsum().reindex(days).astype(float)
    return d[d["CARS"] > 0]


def holidays() -> pd.DataFrame:
    rows = S.config.get("calendar", {}).get("holidays", [])
    h = pd.DataFrame(rows, columns=["name", "start", "end"])
    h["start"], h["end"] = pd.to_datetime(h["start"]), pd.to_datetime(h["end"])
    return h


def measure_all(d: pd.DataFrame, h: pd.DataFrame, unusual: list) -> list[dict]:
    """One row per pattern, measure and year: LOG_EFFECT."""
    odd = pd.Series(False, index=d.index)
    for a, b in unusual:
        odd |= (d.index >= pd.Timestamp(a)) & (d.index <= pd.Timestamp(b))
    hol = pd.Series(False, index=d.index)
    for r in h.itertuples():
        hol |= (d.index >= r.start) & (d.index <= r.end)
    d = d[~odd]
    plain = d[~hol.reindex(d.index)]
    if plain["N"].sum() < MIN_CLAIMS:
        return []
    # weekday correction, from ordinary days
    wd = plain.groupby(plain.index.dayofweek)[["N", "CARS"]].sum()
    factor = (wd["N"] / wd["CARS"]) / (plain["N"].sum() / plain["CARS"].sum())
    d = d.assign(E=d["CARS"] * factor.reindex(d.index.dayofweek).to_numpy())
    plain = d.loc[plain.index]
    rows = []

    def add(group, name, sort, year, a, b, weight="E"):
        """a against b, as logs of claims per (weekday-corrected) car and of cost per claim."""
        if a["N"].sum() < MIN_CLAIMS or b["N"].sum() < MIN_CLAIMS:
            return
        rows.append({"PATTERN_GROUP": group, "PATTERN": name, "SORT": sort, "YEAR": year, "MEASURE": "Claims per car",
                     "LOG": np.log((a["N"].sum() / a[weight].sum()) / (b["N"].sum() / b[weight].sum()))})
        if a["COST"].sum() > 0 and b["COST"].sum() > 0:
            rows.append({"PATTERN_GROUP": group, "PATTERN": name, "SORT": sort, "YEAR": year, "MEASURE": "Cost per claim",
                         "LOG": np.log((a["COST"].sum() / a["N"].sum()) / (b["COST"].sum() / b["N"].sum()))})

    for k, name in enumerate(dict.fromkeys(h["name"])):
        for r in h[h["name"] == name].itertuples():
            days = d.loc[r.start:r.end]
            if len(days) < (r.end - r.start).days + 1:      # partly unusual, or not in the data
                continue
            before = plain.loc[r.start - pd.Timedelta(days=BASE_SEARCH_DAYS):r.start].tail(HOLIDAY_BASE_DAYS)
            after = plain.loc[r.end:r.end + pd.Timedelta(days=BASE_SEARCH_DAYS)].head(HOLIDAY_BASE_DAYS)
            if min(len(before), len(after)) >= MIN_BASE_DAYS:
                add("Holiday", name, k + 1, r.start.year, days, pd.concat([before, after]))

    g = plain.groupby(pd.PeriodIndex(plain.index, freq="M"))
    m = g[["N", "COST", "E"]].sum().where(g.size() >= MIN_MONTH_DAYS)
    m = m.reindex(pd.period_range(m.index.min(), m.index.max(), freq="M"))
    m = m.where(m["N"] >= MIN_CLAIMS)
    # months at the ends have only part of the 13 around them: the edge of the data, not a hole, so leave them out
    inner = m.index[6:-6] if len(m) > 12 else m.index[:0]
    for label, s in (("Claims per car", np.log(m["N"] / m["E"])), ("Cost per claim", np.log((m["COST"] / m["N"]).where(m["COST"] > 0)))):
        gap = (s - s.rolling(13, center=True, min_periods=MIN_WINDOW_MONTHS).mean()).reindex(inner).dropna()
        for per, x in gap.items():
            rows.append({"PATTERN_GROUP": "Month", "PATTERN": MONTHS[per.month - 1], "SORT": per.month, "YEAR": per.year,
                         "MEASURE": label, "LOG": x})

    for year, y in plain.groupby(plain.index.year):
        if len(y) < 250:
            continue
        for k, name in enumerate(WEEKDAYS):
            add("Weekday", name, k + 1, year, y[y.index.day_name() == name], y, weight="CARS")
    return rows


def summarise(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=COLUMNS)
    out = []
    for (group, name, sort, meas), g in pd.DataFrame(rows).groupby(["PATTERN_GROUP", "PATTERN", "SORT", "MEASURE"]):
        x, n = g["LOG"], len(g)
        mean, sd = x.mean(), x.std(ddof=1) if n > 1 else np.nan
        p = float(2 * stats.t.sf(abs(mean) / (sd / np.sqrt(n)), n - 1)) if n > 1 and sd > 0 else np.nan
        out.append({"PATTERN_GROUP": group, "PATTERN": name, "SORT": sort, "MEASURE": meas, "EFFECT": np.expm1(mean),
                    "LOWEST": np.expm1(x.min()), "HIGHEST": np.expm1(x.max()), "YEARS": n, "FIRST_YEAR": g["YEAR"].min(),
                    "LAST_YEAR": g["YEAR"].max(), "SAME_DIRECTION": bool((np.sign(x) == np.sign(mean)).all()), "P_VALUE": p})
    o = pd.DataFrame(out)
    tested = o[(o["YEARS"] >= MIN_YEARS) & o["P_VALUE"].notna()].sort_values("P_VALUE")
    limit = FDR * np.arange(1, len(tested) + 1) / max(len(tested), 1)       # Benjamini-Hochberg
    passed = np.flatnonzero(tested["P_VALUE"].to_numpy() <= limit)
    keep = set(tested.index[:passed.max() + 1]) if len(passed) else set()
    o["HOLDS"] = o.index.isin(keep) & o["SAME_DIRECTION"] & (o["EFFECT"].abs() >= MIN_EFFECT)
    o["TEXT"] = [f"{r.PATTERN}: {r.MEASURE.lower()} {abs(r.EFFECT):.0%} {'higher' if r.EFFECT > 0 else 'lower'} "
                 f"(every year {int(r.FIRST_YEAR)}-{int(r.LAST_YEAR)}, {abs(r.LOWEST if r.EFFECT > 0 else r.HIGHEST):.0%} to "
                 f"{abs(r.HIGHEST if r.EFFECT > 0 else r.LOWEST):.0%})" if r.HOLDS else "" for r in o.itertuples()]
    return o[COLUMNS].sort_values(["PATTERN_GROUP", "MEASURE", "SORT"])


def main() -> None:
    path = S.facts_dir / "fact_claim_patterns.csv"
    vehicles = S.facts_dir / "fact_vehicle.parquet"
    if not vehicles.exists():
        path.unlink(missing_ok=True)
        _log("no fact_vehicle.parquet (cars on cover unknown): nothing to do")
        return
    cutoff, cur = current_year()
    claims = pd.read_csv(S.facts_dir / "fact_claim.csv", usecols=["CLM_NO", "ACC_DATE", "ULTIMATE_CLAIM"],
                         parse_dates=["ACC_DATE"], low_memory=False).dropna(subset=["ACC_DATE"])
    cap = importlib.import_module("07_forecast_seasonal").large_loss_cap(claims)
    cars = pd.read_parquet(vehicles, columns=["COVER_START", "COVER_END"])
    d = daily(cap, claims, cars, pd.Timestamp(cur, 12, 31))
    h = holidays()
    if h.empty:
        _log("no [[calendar.holidays]] in config.toml: months and weekdays only")
    o = summarise(measure_all(d, h, S.config.get("calendar", {}).get("unusual_periods", [])) if len(d) else [])
    o.to_csv(path, index=False, encoding="utf-8")
    _log(f"{len(o)} patterns tested, {int(o['HOLDS'].sum()) if len(o) else 0} hold")
    for t in o.loc[o["HOLDS"].astype(bool), "TEXT"]:
        _log("  " + t)


if __name__ == "__main__":
    main()
