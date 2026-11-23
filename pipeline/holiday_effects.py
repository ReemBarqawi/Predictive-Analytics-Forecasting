"""
pipeline/holiday_effects.py
===========================
Holidays that move through the calendar (config.toml [calendar]): their dates, worked out from rules, and their effect
on motor claims, for step 07 (forecast) and step 26 (patterns).

Effect of a holiday: claims per day in it against the BASE_DAYS ordinary days on each side, corrected for the weekday,
averaged (in logs) over its occurrences in the EFFECT_YEARS before a date. Only claims up to that date are used, so a
backtest sees what was known then. Fewer than MIN_OCCURRENCES, or too few claims: no effect.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from settings import S

# Method constants
BASE_DAYS = 28
MIN_AFTER_DAYS = 14            # the last holiday before a date may have part of its days after
SEARCH_DAYS = 70               # how far before a holiday its ordinary days may be
EFFECT_YEARS = 8
MIN_OCCURRENCES = 2
MIN_CLAIMS = 100               # in the holiday, and in its ordinary days


def unusual_periods() -> list:
    return [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in S.config.get("calendar", {}).get("unusual_periods", [])]


def holidays(first: pd.Timestamp, last: pd.Timestamp) -> pd.DataFrame:
    """Every occurrence between two dates of the holidays in [calendar] (name, start, end), worked out from their rules."""
    rows = []
    hijri = pd.read_csv(Path(__file__).with_name("umm_al_qura.csv"), parse_dates=["START"])
    hijri["NEXT"] = hijri["START"].shift(-1)
    for r in S.config.get("calendar", {}).get("holidays", []):
        kind, month, day, days = r["calendar"], int(r["month"]), int(r["day"]), int(r["days"])
        if kind == "hijri":
            starts = hijri[(hijri["HIJRI_MONTH"] == month) & hijri["NEXT"].notna()]
            pairs = [(s + pd.Timedelta(days=day - 1), n) for s, n in zip(starts["START"], starts["NEXT"])]
            if last > hijri["START"].max():
                raise SystemExit(f"umm_al_qura.csv ends {hijri['START'].max().date()}, before the data: extend it")
        elif kind == "gregorian":
            pairs = [(s, s + pd.offsets.MonthBegin(1)) for s in
                     (pd.Timestamp(y, month, day) for y in range(first.year - 1, last.year + 2))]
        else:
            raise SystemExit(f"[calendar] holiday {r['name']}: calendar = '{kind}': use hijri or gregorian")
        for s, month_end in pairs:
            e = (s + pd.Timedelta(days=days) if days else month_end) - pd.Timedelta(days=1)
            if e >= first and s <= last:
                rows.append((r["name"], s, e))
    return pd.DataFrame(rows, columns=["name", "start", "end"])


class HolidayEffects:
    def __init__(self, accident_dates: pd.Series):
        d = pd.to_datetime(accident_dates).dropna().dt.normalize()
        self.day = d.value_counts().sort_index().astype(float)
        self.day = self.day.reindex(pd.date_range(self.day.index.min(), self.day.index.max()), fill_value=0.0)
        self.odd = unusual_periods()
        self.table = holidays(self.day.index[0], self.day.index[-1] + pd.DateOffset(years=2))
        self._cache: dict = {}

    def _unusual(self, start, end) -> bool:
        return any(start <= b and end >= a for a, b in self.odd)

    def effects(self, upto: pd.Timestamp) -> dict:
        """{holiday: (effect as a share, occurrences)} from what was known at `upto`."""
        upto = pd.Timestamp(upto).normalize()
        if upto in self._cache:
            return self._cache[upto]
        d = self.day.loc[upto - pd.DateOffset(years=EFFECT_YEARS):upto]
        out: dict = {}
        if d.sum() > 0:
            free = pd.Series(True, index=d.index)
            for r in self.table.itertuples():
                free &= ~((d.index >= r.start) & (d.index <= r.end))
            for a, b in self.odd:
                free &= ~((d.index >= a) & (d.index <= b))
            wd = d[free].groupby(d[free].index.dayofweek).mean()
            e = d / (wd / wd.mean()).reindex(d.index.dayofweek).to_numpy()
            plain = e[free]
            for name, g in self.table.groupby("name"):
                x = []
                for r in g.itertuples():
                    if r.start < d.index[0] or r.end > upto or self._unusual(r.start, r.end):
                        continue
                    before = plain.loc[r.start - pd.Timedelta(days=SEARCH_DAYS):r.start].tail(BASE_DAYS)
                    after = plain.loc[r.end:r.end + pd.Timedelta(days=SEARCH_DAYS)].head(BASE_DAYS)
                    inside, base = d.loc[r.start:r.end], d.reindex(before.index.append(after.index))
                    if (len(before) == BASE_DAYS and len(after) >= MIN_AFTER_DAYS and inside.sum() >= MIN_CLAIMS
                            and base.sum() >= MIN_CLAIMS):
                        x.append(np.log(e.loc[r.start:r.end].mean() / pd.concat([before, after]).mean()))
                if len(x) >= MIN_OCCURRENCES:
                    out[name] = (float(np.expm1(np.mean(x))), len(x))
        self._cache[upto] = out
        return out

    def factor(self, months: pd.PeriodIndex, upto: pd.Timestamp) -> pd.Series:
        """Each month's claims against the same month without its holidays (1.0 = none), with the effects known at `upto`.
        A holiday inside an unusual period is left as it was."""
        eff, out = self.effects(upto), pd.Series(1.0, index=months)
        for r in self.table.itertuples():
            if r.name not in eff or self._unusual(r.start, r.end):
                continue
            days = pd.period_range(r.start, r.end, freq="D").asfreq("M").value_counts()
            for m, n in days.items():
                if m in out.index:
                    out[m] += eff[r.name][0] * n / m.days_in_month
        return out
