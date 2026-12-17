"""
basis_premium.py — claims never depend on how premium is shown (user 2026-12-16).

On the loss basis step 01 / 20 take commission off every policy's premium. Every method that estimates claims "per
riyal of premium" (reserving's Cape Cod, the claims forecast, the other lines' loss-ratio forecast) would then learn
its rate on after-commission premium and apply it to a year with another commission share (commission rose after
2023), so the two bases gave different claims. The rule:

  * claims rates are learnt on, and applied to, the FULL premium (premium + commission) on both bases;
  * premium figures a page shows follow the basis: full premium x K, K = after-commission / full premium.
    History: each written month's own K. Forecast: K of the last 12 written months (the commission share today).

full_view() makes one step (its own process) read the full premium wherever it reads a policy's or the earned
premium, so the step's method runs unchanged on full premium. The step then converts its shown premium outputs with
to_basis_*(). On the combined basis premium is already full: everything here does nothing.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from settings import S, premium_after_commission

_read_csv, _read_parquet = pd.read_csv, pd.read_parquet
_ON = False
# file -> (premium columns to make full, how): "comm" = + COMMISSION of the row, "ep" = EARNED_FULL_PREMIUM
_FILES = {"fact_policy.csv": (("TOTAL_PREMIUM",), "comm"),
          "fact_policy_pricing.csv": (("TOTAL_PREMIUM", "charged_premium"), "comm"),
          "fact_line_policy.parquet": (("TOTAL_PREMIUM",), "comm"),
          "fact_earned_premium.csv": (("EARNED_PREMIUM",), "ep")}


def active() -> bool:
    """True when premium is shown after commission, so a full premium differs from the basis one."""
    return premium_after_commission()


def is_full_view() -> bool:
    return _ON


def _full(name, df: pd.DataFrame, cols, how, added) -> pd.DataFrame:
    if how == "comm" and "COMMISSION" in df:
        c = df["COMMISSION"].fillna(0.0)
        for col in cols:
            if col in df:
                df[col] = df[col] + c
    elif how == "ep" and "EARNED_FULL_PREMIUM" in df:
        df["EARNED_PREMIUM"] = df["EARNED_FULL_PREMIUM"]
    return df.drop(columns=[c for c in added if c in df.columns])


def _wrap(reader, kw_cols):
    def read(path, *a, **kw):
        name = getattr(path, "name", str(path).replace("\\", "/").split("/")[-1])
        spec = _FILES.get(name)
        if spec is None:
            return reader(path, *a, **kw)
        cols, how = spec
        need = "COMMISSION" if how == "comm" else "EARNED_FULL_PREMIUM"
        sel = kw.get(kw_cols)
        added = []
        if sel is not None and not callable(sel):
            sel = list(sel)
            if not any(c in sel for c in cols):
                return reader(path, *a, **kw)
            if need not in sel:
                sel.append(need)
                added.append(need)
            kw[kw_cols] = sel
        df = reader(path, *a, **kw)
        return _full(name, df, cols, how, added)
    return read


def full_view() -> None:
    """From here on, this process reads every policy's premium and the earned premium as FULL premium (loss basis
    only). Call once, at the start of a step whose method estimates claims from premium (steps 07, 14, 22)."""
    global _ON
    if not active() or _ON:
        return
    pd.read_csv = _wrap(_read_csv, "usecols")
    pd.read_parquet = _wrap(_read_parquet, "columns")
    _ON = True


def read_basis_csv(*a, **kw) -> pd.DataFrame:
    """A read that bypasses full_view(): the basis premium as the file holds it."""
    return _read_csv(*a, **kw)


# ---------------------------------------------------------------------------- K: after-commission / full premium
def _policies(line: bool) -> pd.DataFrame:
    if line:
        p = _read_parquet(S.facts_dir / "fact_line_policy.parquet",
                          columns=["CLASS_DESC", "POLICY_TYPE_DESC", "POLICY_EFFECTIVE_DATE", "TOTAL_PREMIUM",
                                   "COMMISSION", "EXCLUDE_REASON"])
        p = p[p["EXCLUDE_REASON"].fillna("") == ""].assign(ZONE="")       # the other lines' forecast is by class
        p["POLICY_EFFECTIVE_DATE"] = pd.to_datetime(p["POLICY_EFFECTIVE_DATE"], errors="coerce")
        p = p.dropna(subset=["POLICY_EFFECTIVE_DATE"])
        p["M"] = p["POLICY_EFFECTIVE_DATE"].dt.to_period("M")
    else:
        # motor: the policies and the written month exactly as step 07's page months (_written_inputs): the policy
        # year, in the month it starts (January / December when it starts in another year)
        p = _read_csv(S.facts_dir / "fact_policy_pricing.csv", usecols=["POLICY_YEAR", "CLASS_DESC", "ZONE",
                      "POLICY_TYPE_DESC", "POLICY_EFFECTIVE_DATE", "TOTAL_PREMIUM", "COMMISSION"],
                      parse_dates=["POLICY_EFFECTIVE_DATE"])
        eff = p["POLICY_EFFECTIVE_DATE"]
        number = np.where(eff.dt.year == p["POLICY_YEAR"], eff.dt.month, np.where(eff.dt.year < p["POLICY_YEAR"], 1, 12))
        p["M"] = pd.PeriodIndex(year=p["POLICY_YEAR"], month=number, freq="M")
    p["COMMISSION"] = p["COMMISSION"].fillna(0.0)
    p["FULL"] = p["TOTAL_PREMIUM"] + p["COMMISSION"]
    return p


class Factors:
    """K = after-commission premium / full premium, from the written policies: per month (history) and for the last
    12 written months up to the data's end (the forecast), for the portfolio, each class and each segment."""

    def __init__(self, line: bool = False, end: pd.Period | None = None):
        p = _policies(line)
        if end is None:          # the report's as-of month (a few policies are dated after it)
            from settings import report_as_of
            end = pd.Period(report_as_of(), freq="M")
        self.end = end
        last = p[(p["M"] > end - 12) & (p["M"] <= end)]

        def k(df, by):
            g = df.groupby(by)[["TOTAL_PREMIUM", "FULL"]].sum() if by else df[["TOTAL_PREMIUM", "FULL"]].sum().to_frame().T
            return (g["TOTAL_PREMIUM"] / g["FULL"].where(g["FULL"] > 0))

        self.month_portfolio = k(p, ["M"])
        self.month_class = k(p, ["CLASS_DESC", "M"])
        self.year_portfolio = k(p.assign(Y=p["M"].dt.year), ["Y"])
        self.last_portfolio = float(k(last, None).iloc[0])
        self.last_class = k(last, ["CLASS_DESC"])
        self.last_segment = k(last, ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC"])

    def for_rows(self, seg: pd.Series, month: pd.Series, forecast: pd.Series) -> np.ndarray:
        """K per row: seg = "PORTFOLIO" or a class; month = the row's month; forecast = True for a forecast row."""
        m = pd.PeriodIndex(pd.to_datetime(month), freq="M")
        port = seg.astype(str).str.upper().eq("PORTFOLIO").to_numpy()
        hist = np.where(port, self.month_portfolio.reindex(m).to_numpy(),
                        self.month_class.reindex(pd.MultiIndex.from_arrays([seg.astype(str), m])).to_numpy())
        last = np.where(port, self.last_portfolio, seg.astype(str).map(self.last_class).to_numpy(dtype=float))
        k = np.where(forecast.to_numpy(), last, hist)
        k = np.where(np.isnan(k), last, k)                     # a month or class with no written premium: today's K
        return np.where(np.isnan(k), self.last_portfolio, k)

    def for_segments(self, df: pd.DataFrame) -> np.ndarray:
        idx = pd.MultiIndex.from_frame(df[["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC"]].astype(str))
        k = self.last_segment.reindex(idx).to_numpy()
        k = np.where(np.isnan(k), df["CLASS_DESC"].astype(str).map(self.last_class).to_numpy(dtype=float), k)
        return np.where(np.isnan(k), self.last_portfolio, k)


def scale(df: pd.DataFrame, k: np.ndarray, premium: list[str], ratios: list[str]) -> pd.DataFrame:
    """Premium columns x K; loss-ratio columns / K (claims stay as they are)."""
    k = np.asarray(k, dtype=float)
    for c in premium:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce") * k
    for c in ratios:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce") / np.where(k > 0, k, np.nan)
    return df


FORECAST_PREMIUM_COLS = ["FORECAST_PREMIUM", "PREMIUM_P10", "PREMIUM_P90", "FORECAST_RENEWALS", "FORECAST_NEW_BUSINESS"]
FORECAST_RATIO_COLS = ["FORECAST_LOSS_RATIO", "LOSS_RATIO_P10", "LOSS_RATIO_P90", "LOSS_RATIO_P10_EX_LARGE",
                       "LOSS_RATIO_P90_EX_LARGE"]


def to_basis_forecast_file(path, f: Factors) -> None:
    """A monthly forecast file (fact_forecast_seasonal / _motor_class / fact_line_forecast) to the basis."""
    if not path.exists():
        return
    df = _read_csv(path)
    fc = df["PERIOD_TYPE"].astype(str).str.lower().ne("actual")
    k = f.for_rows(df["SEGMENT_ID"], df["MONTH_DATE"], fc)
    scale(df, k, FORECAST_PREMIUM_COLS, FORECAST_RATIO_COLS).to_csv(path, index=False, encoding="utf-8")


def _rewrite(path, fn) -> None:
    if path.exists():
        fn(_read_csv(path)).to_csv(path, index=False, encoding="utf-8")


def convert_step07(facts_dir) -> None:
    """Step 07 ran on full premium (full_view): its shown premium outputs to the basis. Claims are not touched."""
    if not is_full_view():
        return
    f = Factors()
    cls_path, book_path = facts_dir / "fact_forecast_motor_class.csv", facts_dir / "fact_forecast_seasonal.csv"
    full_cls = _read_csv(cls_path) if cls_path.exists() else None
    to_basis_forecast_file(cls_path, f)
    if full_cls is not None and book_path.exists():
        # the book's months = its classes' months on the basis too: the book's K per month is its classes' together
        key = ["FORECAST_HORIZON", "MONTH_DATE"]
        conv = _read_csv(cls_path)
        k = (conv.groupby(key)["FORECAST_PREMIUM"].sum() / full_cls.groupby(key)["FORECAST_PREMIUM"].sum()
             .where(lambda s: s != 0))
        book = _read_csv(book_path)
        full_book = book.copy()
        fc = book["PERIOD_TYPE"].astype(str).str.lower().ne("actual")
        kb = pd.MultiIndex.from_frame(book[key]).map(k).to_numpy(dtype=float)
        kb = np.where(np.isnan(kb), f.for_rows(book["SEGMENT_ID"], book["MONTH_DATE"], fc), kb)
        scale(book, kb, FORECAST_PREMIUM_COLS, FORECAST_RATIO_COLS).to_csv(book_path, index=False, encoding="utf-8")
    else:
        full_book = _read_csv(book_path) if book_path.exists() else None
        to_basis_forecast_file(book_path, f)
    # the trend factor: next year's loss ratio / this year's, on the basis (the commission share differs between them)
    book = _read_csv(book_path) if book_path.exists() else None
    tpath = facts_dir / "fact_trend_factor.csv"
    if book is not None and tpath.exists():
        cur = report_year()
        act = book[(book["PERIOD_TYPE"] == "actual") & (pd.to_datetime(book["MONTH_DATE"]).dt.year == cur)]
        ahead = book[(book["PERIOD_TYPE"] == "forecast") & (book["FORECAST_HORIZON"] == "12M")]
        k_cur, k_next = _k_of(act, full_book), _k_of(ahead, full_book)
        if k_cur == k_cur and k_next == k_next and k_next > 0:
            _rewrite(tpath, lambda d: scale(d, np.full(len(d), k_cur / k_next), ["TREND_FACTOR", "TREND_FACTOR_RAW"], []))
    for name, col in (("fact_renewal_forecast.csv", "RENEWAL_PREMIUM"), ("fact_new_business.csv", "NB_PREMIUM")):
        _rewrite(facts_dir / name, lambda d, col=col: scale(d, f.for_segments(d), [col], []))
    _rewrite(facts_dir / "fact_forecast_nb_relativity.csv",
             lambda d: scale(d, d["YEAR"].map(f.year_portfolio).fillna(f.last_portfolio).to_numpy(), ["N_PREM", "R_PREM"], []))

    # Year outlook: each month's K (history its own, forecast today's), a year's K = premium-weighted over its months
    mpath, ypath = facts_dir / "fact_year_outlook_months.csv", facts_dir / "fact_year_outlook.csv"
    if not mpath.exists():
        return
    m = _read_csv(mpath)
    fc = m["PERIOD_TYPE"].astype(str).str.lower().ne("actual")
    m["_K"] = f.for_rows(pd.Series("PORTFOLIO", index=m.index), pd.PeriodIndex(m["MONTH"].astype(str), freq="M").to_timestamp(), fc)
    m["_F"] = pd.to_numeric(m["EARNED_PREMIUM"], errors="coerce")
    m["_B"] = m["_F"] * m["_K"]

    def k_of(g):
        return g["_B"].sum() / g["_F"].sum() if g["_F"].sum() else np.nan
    k_period = {key: k_of(g) for key, g in m.groupby(["YEAR", "YEAR_PERIOD"])}
    k_ytd = {y: k_of(g) for y, g in m[~fc].groupby("YEAR")}
    ky = np.array([k_period.get((r.YEAR, r.YEAR_PERIOD), np.nan) for r in m.itertuples()])
    m["EARNED_PREMIUM"] = m["_B"]
    scale(m, ky, ["YEAR_PREMIUM"], ["YEAR_LOSS_RATIO", "YEAR_LOSS_RATIO_P10", "YEAR_LOSS_RATIO_P90"])
    m.drop(columns=["_K", "_F", "_B"]).to_csv(mpath, index=False, encoding="utf-8")

    def year_k(d):
        k = [k_ytd.get(r.YEAR, np.nan) if r.PERIOD == "YEAR_TO_DATE" else k_period.get((r.YEAR, r.PERIOD), np.nan)
             for r in d.itertuples()]
        k = np.array(k, dtype=float)
        return np.where(np.isnan(k), f.last_portfolio, k)
    _rewrite(ypath, lambda d: scale(d, year_k(d), ["PREMIUM", "PREMIUM_P10", "PREMIUM_P90"],
                                    ["LOSS_RATIO", "LOSS_RATIO_P10", "LOSS_RATIO_P90"]))


def convert_step22(path) -> None:
    """Step 22 ran on full premium (full_view): fact_line_forecast's premium to the basis, by class; the method
    table's 12-month premium and loss ratio with the same K (today's, per class)."""
    if not is_full_view():
        return
    f = Factors(line=True)
    to_basis_forecast_file(path, f)
    meth = path.parent / "fact_line_forecast_method.csv"
    _rewrite(meth, lambda d: scale(d, d["CLASS_DESC"].astype(str).map(f.last_class).fillna(f.last_portfolio).to_numpy(),
                                   ["PREMIUM_12M"], ["LOSS_RATIO"]))


def report_year() -> int:
    from settings import report_as_of
    return report_as_of().year


def _k_of(rows: pd.DataFrame, full_book: pd.DataFrame) -> float:
    """Basis premium / full premium of these rows of the book (the same rows before the conversion)."""
    if rows.empty or full_book is None:
        return np.nan
    full = pd.to_numeric(full_book.loc[rows.index, "FORECAST_PREMIUM"], errors="coerce").sum()
    return float(pd.to_numeric(rows["FORECAST_PREMIUM"], errors="coerce").sum() / full) if full else np.nan
