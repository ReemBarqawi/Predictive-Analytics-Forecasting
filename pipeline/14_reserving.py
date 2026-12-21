"""
pipeline/14_reserving.py
========================
Claims to ultimate: the only place the pipeline estimates each segment's final claims cost
(docs/METRIC_STANDARD.md, layer 4). Step 05 reads it for every policy year, so all years are on
one method and comparable.

[PROVISIONAL, NEEDS ACTUARY REVIEW: docs/TASK_PLAN.md decision 6] Method chosen 2026-11-10.

Basis: the report's written (policy) year. For each segment x policy year:

    ultimate = recorded + premium x expected loss ratio x (1 - share expected to be recorded by now)

  - recorded: paid + case reserve on those policies (fact_claim), accidents up to the valuation
    quarter. Claims after it (the part-quarter the extract runs into) are counted in the
    "still to come" term instead, so nothing is counted twice.
  - share expected to be recorded: the policies' premium is earned month by month
    (fact_earned_premium); each accident quarter is 1 / its factor to ultimate recorded
    (pipeline/development.py, the same chain-ladder pattern as the forecast), and accident quarters
    after the valuation have nothing recorded yet. So "still to come" covers both late reporting
    and cover not yet run.
  - expected loss ratio (Bornhuetter-Ferguson a priori): Cape Cod for each class x policy type
    over the latest CAPE_COD_YEARS policy years (recorded / premium x share recorded), blended
    toward the portfolio's by Buhlmann-Straub credibility measured from the data (pipeline/credibility.py,
    2026-12-15; was classical on the claim count, [credibility] full_standard_claims). Nothing is typed in.
  - claim counts the same way, with the reported-count pattern and a claims-per-premium rate.

Backtest (Oracle, 2026-11-10; 5 past valuations, recorded-at-the-time rebuilt from the triangle's
pattern, compared with today's estimate of the same policy year): mean abs error BF 10.0%,
chain-ladder 7.4%, recorded only (the old rule for past years) 44.6%. BF lags when loss ratios turn
(2023 at 2023Q2: +39%); chain-ladder is unstable while a year is young (2022 at 2022Q2: +32%).
BF is kept as the headline, the plan's method for an immature year; ULTIMATE_CHAIN_LADDER is
written beside it so the range is visible (2024: BF 97.2% vs chain-ladder 113.3% loss ratio).

Without claim triangles (the synthetic source, whose ULTIMATE_CLAIM already includes IBNR) the
recorded figures are used as ultimate.

Output: <facts>/fact_claims_ultimate.csv, one row per ZONE x CLASS_DESC x POLICY_TYPE_DESC x POLICY_YEAR
        <facts>/fact_claims_large.csv, the part of it that is large claims (report pages only)
"""
from __future__ import annotations


import numpy as np
import pandas as pd

from settings import S, current_year
from development import TRIANGLES, reported_share, valuation_quarter
from large_claims import above, claim_list, motor_caps, share_check, spread
import basis_premium

SEG = ["ZONE", "CLASS_DESC", "POLICY_TYPE_DESC"]
KEYS = SEG + ["POLICY_YEAR"]
GROUP = ["CLASS_DESC", "POLICY_TYPE_DESC"]
# Method constant: the expected loss ratio is measured over the latest three policy years, recent
# enough to reflect today's book, long enough to be stable.
CAPE_COD_YEARS = 3
import credibility as cred
import windows


def _log(m: str) -> None:
    print(f"[reserving] {m}", flush=True)


def load(last_q: pd.Period | None):
    ep = pd.read_csv(S.facts_dir / "fact_earned_premium.csv",
                     usecols=KEYS + ["MONTH_DATE", "EARNED_PREMIUM"], parse_dates=["MONTH_DATE"])
    pol = pd.read_csv(S.facts_dir / "fact_policy.csv", usecols=["POLICY_NO", "POLICY_YEAR"] + SEG).drop_duplicates(["POLICY_NO", "POLICY_YEAR"])
    cl = pd.read_csv(S.facts_dir / "fact_claim.csv",
                     usecols=["POLICY_NO", "POLICY_YEAR", "CLM_NO", "ACC_DATE", "POLICY_MATCHED", "ULTIMATE_CLAIM"],
                     parse_dates=["ACC_DATE"], low_memory=False)
    cl = cl[cl["POLICY_MATCHED"].astype(str).str.lower() == "true"].merge(pol, on=["POLICY_NO", "POLICY_YEAR"])
    to_val = (pd.Series(True, index=cl.index) if last_q is None
              else cl["ACC_DATE"].dt.to_period("Q") <= last_q)
    cl = cl.assign(TO_VALUATION=to_val.astype(int), CLAIM_TO_VAL=cl["ULTIMATE_CLAIM"].where(to_val, 0.0))
    rec = cl.groupby(KEYS).agg(
        REPORTED_CLAIMS=("ULTIMATE_CLAIM", "sum"), REPORTED_CLAIM_COUNT=("CLM_NO", "size"),
        RECORDED_TO_VAL=("CLAIM_TO_VAL", "sum"), COUNT_TO_VAL=("TO_VALUATION", "sum"))
    return ep, rec


def expected_shares(ep: pd.DataFrame, shares: dict[str, pd.Series], last_q: pd.Period) -> pd.DataFrame:
    """Premium-weighted share of each segment x policy year's claims expected to be recorded by now."""
    aq = ep["MONTH_DATE"].dt.to_period("Q")
    out = ep.groupby(KEYS)["EARNED_PREMIUM"].sum().rename("WRITTEN_PREMIUM").to_frame()
    for col, share in shares.items():
        first = share.index.min()
        s = np.where(aq > last_q, 0.0,                                  # cover not yet run
                     np.where(aq < first, 1.0, share.reindex(aq).fillna(1.0).to_numpy()))
        out[f"SHARE_{col}"] = (ep["EARNED_PREMIUM"] * s).groupby([ep[k] for k in KEYS]).sum() / out["WRITTEN_PREMIUM"]
    return out.fillna({"SHARE_CLAIMS_COST": 1.0, "SHARE_CLAIM_COUNT": 1.0})


def expected_rates(df: pd.DataFrame, cur_year: int) -> pd.DataFrame:
    """Cape Cod rate (claims per unit of premium used up) per class x policy type, blended toward the portfolio by
    Buhlmann-Straub credibility: Z = premium used / (premium used + K), K from every policy year up to cur_year
    (each class x type's rate relative to the portfolio's that year)."""
    yr = df[df["POLICY_YEAR"] <= cur_year].assign(USED=lambda d: d["WRITTEN_PREMIUM"] * d["SHARE_CLAIMS_COST"])
    yr = yr.groupby("POLICY_YEAR")[["RECORDED_TO_VAL", "USED"]].sum().sort_index()
    n_years, tab = windows.choose(yr["RECORDED_TO_VAL"] / yr["USED"].replace(0, np.nan), yr["USED"], fixed=CAPE_COD_YEARS)
    _log(windows.describe("Cape Cod window", n_years, tab))
    w = df[(df["POLICY_YEAR"] <= cur_year) & (df["POLICY_YEAR"] > cur_year - n_years)]
    rows, portfolio = [], {}
    for name, rec, share in (("ELR", "RECORDED_TO_VAL", "SHARE_CLAIMS_COST"),
                             ("ECR", "COUNT_TO_VAL", "SHARE_CLAIM_COUNT")):
        used = w["WRITTEN_PREMIUM"] * w[share]
        port = portfolio[name] = w[rec].sum() / used.sum()
        g = w.assign(USED=used).groupby(GROUP).agg(REC=(rec, "sum"), USED=("USED", "sum"),
                                                   N=("COUNT_TO_VAL", "sum"))
        hist = df[df["POLICY_YEAR"] <= cur_year].assign(USED=lambda d: d["WRITTEN_PREMIUM"] * d[share])
        hist = hist.groupby(GROUP + ["POLICY_YEAR"])[[rec, "USED"]].sum().reset_index()
        hist["X"] = hist[rec] / hist["USED"].replace(0, np.nan)
        k, _, _ = cred.k_from_periods(hist, GROUP, "POLICY_YEAR", "X", "USED")
        _log(cred.describe(f"credibility of {name}", k, "of premium used"))
        z = cred.weight(g["USED"], k)
        rows.append((z * (g["REC"] / g["USED"].replace(0, np.nan)).fillna(port) + (1 - z) * port).rename(name))
        if name == "ELR":
            rows.append(z.rename("CREDIBILITY_Z"))
            _log(f"expected loss ratio (Cape Cod, policy years {cur_year - n_years + 1}-{cur_year}): "
                 f"portfolio {port:.1%}")
    out = pd.concat(rows, axis=1).reset_index()
    out.attrs["portfolio"] = portfolio
    return out


def ultimates(ep: pd.DataFrame, rec: pd.DataFrame, shares: dict | None, last_q, cur_year: int, cutoff) -> pd.DataFrame:
    """Each segment x policy year's ultimate claims and counts from its recorded claims (see the module's text)."""
    if shares is not None:
        df = expected_shares(ep, shares, last_q).join(rec, how="left").fillna(0.0).reset_index()
        rates = expected_rates(df, cur_year)
        df = df.merge(rates, on=GROUP, how="left")
        # A class x policy type with no business in the window (e.g. an old product) takes the portfolio's
        df = df.fillna({**rates.attrs["portfolio"], "CREDIBILITY_Z": 0.0})
        p = df["WRITTEN_PREMIUM"]
        df["ULTIMATE_CLAIMS"] = np.maximum(
            df["REPORTED_CLAIMS"], df["RECORDED_TO_VAL"] + p * df["ELR"] * (1 - df["SHARE_CLAIMS_COST"]))
        df["ULTIMATE_CLAIM_COUNT"] = np.maximum(
            df["REPORTED_CLAIM_COUNT"], df["COUNT_TO_VAL"] + p * df["ECR"] * (1 - df["SHARE_CLAIM_COUNT"]))
        # Chain-ladder on the same basis, for the actuary's comparison only (not used by any page):
        # each year's own experience so far, grossed up by the share recorded.
        df["ULTIMATE_CHAIN_LADDER"] = np.maximum(
            df["REPORTED_CLAIMS"],
            df["RECORDED_TO_VAL"] / df["SHARE_CLAIMS_COST"].where(df["SHARE_CLAIMS_COST"] > 0)).fillna(df["ULTIMATE_CLAIMS"])
        df["METHOD"] = "Bornhuetter-Ferguson (Cape Cod)"
        _log(f"valuation {last_q} (claims to {cutoff.date()}); development pattern from the warehouse triangles")
    else:
        _log("no claim triangles for this source: recorded claims used as ultimate")
        df = ep.groupby(KEYS)["EARNED_PREMIUM"].sum().rename("WRITTEN_PREMIUM").to_frame() \
               .join(rec, how="left").fillna(0.0).reset_index()
        df["SHARE_CLAIMS_COST"] = df["SHARE_CLAIM_COUNT"] = 1.0
        df["ELR"] = df["ECR"] = df["CREDIBILITY_Z"] = np.nan
        df["ULTIMATE_CLAIMS"], df["ULTIMATE_CLAIM_COUNT"] = df["REPORTED_CLAIMS"], df["REPORTED_CLAIM_COUNT"]
        df["ULTIMATE_CHAIN_LADDER"] = df["ULTIMATE_CLAIMS"]
        df["METHOD"] = "Recorded (no triangles)"
    return df


def large_part(full: pd.DataFrame, cur_year: int, cutoff) -> None:
    """The large-claims part of each segment x policy year, for the pages that leave it out (large_claims.py): recorded
    above the caps, the paid part of it, and what is charged back (spread). Nothing above uses it."""
    c = pd.read_csv(S.facts_dir / "fact_claim.csv", usecols=["POLICY_NO", "POLICY_YEAR", "CLM_NO", "ACC_DATE", "COB_DESC",
                    "POLICY_TYPE_DESC", "POLICY_MATCHED", "ULTIMATE_CLAIM", "TOTAL_PAID"], parse_dates=["ACC_DATE"],
                    low_memory=False).dropna(subset=["ACC_DATE"]).reset_index(drop=True)
    caps = motor_caps(c)
    c["X"], c["XP"] = above(c["ULTIMATE_CLAIM"], caps), above(c["TOTAL_PAID"], caps)
    c = c[c["POLICY_MATCHED"].astype(str).str.lower() == "true"]
    pol = pd.read_csv(S.facts_dir / "fact_policy.csv", usecols=["POLICY_NO", "POLICY_YEAR"] + SEG).drop_duplicates(["POLICY_NO", "POLICY_YEAR"])
    m = c.drop(columns="POLICY_TYPE_DESC").assign(CAP=caps[c.index]).merge(pol, on=["POLICY_NO", "POLICY_YEAR"])
    g = m.groupby(KEYS).agg(X=("X", "sum"), XP=("XP", "sum"), CAP=("CAP", "max"))
    d = full.set_index(KEYS).join(g).fillna({"X": 0.0, "XP": 0.0})
    d["EXPOSED"] = d["WRITTEN_PREMIUM"] * (d["SHARE_CLAIMS_COST"] if "SHARE_CLAIMS_COST" in d else 1.0)
    d = d.reset_index()
    d["PRODUCT"] = d["CLASS_DESC"] + " / " + d["POLICY_TYPE_DESC"]
    y = d.groupby(["PRODUCT", "POLICY_YEAR"], as_index=False).agg(
        EXPOSED=("EXPOSED", "sum"), EXCESS=("X", "sum"), PAID=("XP", "sum"), RECORDED=("REPORTED_CLAIMS", "sum"))
    y = spread(y.assign(BOOK="Motor"), "PRODUCT", cur_year, "BOOK").drop(columns="BOOK")   # products lean on all motor
    chk = share_check(y, "PRODUCT")
    # a segment's part of its line's charge is its part of the line's premium (its own large claims when there is none)
    y = y.drop(columns=["EXCESS", "PAID", "RECORDED"]).rename(columns={"EXPOSED": "LINE_EXPOSED"}).merge(
        chk[["LINE", "POLICY_YEAR", "OVER_LIMIT"]].rename(columns={"LINE": "PRODUCT"}), on=["PRODUCT", "POLICY_YEAR"])
    d = d.merge(y, on=["PRODUCT", "POLICY_YEAR"], how="left")
    for to, col, own in (("CHARGE", "SPREAD", "X"), ("CHARGE_PAID", "PAID_SPREAD", "XP")):
        d[to] = np.where(d["LINE_EXPOSED"] > 0, d[col] * d["EXPOSED"] / d["LINE_EXPOSED"].where(d["LINE_EXPOSED"] > 0),
                         np.where(d["SPREAD_SOURCE"].str.startswith("no premium"), d[own], 0.0))
    part = d[KEYS + ["WRITTEN_PREMIUM"]].assign(LARGE_CLAIMS=d["X"], LARGE_REPORTED=d["X"], CAP=d["CAP"], LARGE_PAID=d["XP"],
                          LARGE_SPREAD=d["CHARGE"], LARGE_SPREAD_PAID=d["CHARGE_PAID"], SPREAD_RATE=d["RATE"],
                          SPREAD_SOURCE=d["SPREAD_SOURCE"], LARGE_DEPENDENT=d["OVER_LIMIT"])
    part.to_csv(S.facts_dir / "fact_claims_large.csv", index=False, encoding="utf-8")
    line = c["COB_DESC"].astype(str) + " / " + c["POLICY_TYPE_DESC"].astype(str)
    claim_list(c, "ULTIMATE_CLAIM", line, caps[c.index], cutoff).to_csv(
        S.facts_dir / "fact_large_claims.csv", index=False, encoding="utf-8")
    chk.to_csv(S.facts_dir / "fact_large_claims_check.csv", index=False, encoding="utf-8")
    for r in chk[chk["OVER_LIMIT"] & chk["POLICY_YEAR"].between(cur_year - 4, cur_year)].itertuples():
        _log(f"WARNING large claims are {r.SHARE:.2%} of {r.LINE} {r.POLICY_YEAR}, unusual for it (limit {r.LIMIT:.2%}): look before leaving them out")
    yr = part.groupby("POLICY_YEAR")[["LARGE_CLAIMS", "LARGE_SPREAD"]].sum() / 1e6
    _log("large claims recorded above the caps (charged back): " + ", ".join(
        f"{k} {v.LARGE_CLAIMS:,.1f}M ({v.LARGE_SPREAD:,.1f}M)" for k, v in yr.loc[cur_year - 4:cur_year].iterrows()))


def basis_written_premium() -> pd.Series:
    """WRITTEN_PREMIUM as the basis shows it (after commission on the loss basis), per segment x policy year."""
    ep = basis_premium.read_basis_csv(S.facts_dir / "fact_earned_premium.csv", usecols=KEYS + ["EARNED_PREMIUM"])
    return ep.groupby(KEYS)["EARNED_PREMIUM"].sum()


def to_basis(df: pd.DataFrame, wp: pd.Series) -> pd.DataFrame:
    """The output's WRITTEN_PREMIUM back to the basis; the claims, worked out on full premium, stay."""
    if basis_premium.is_full_view():
        df["WRITTEN_PREMIUM"] = pd.MultiIndex.from_frame(df[KEYS]).map(wp).to_numpy()
        df["WRITTEN_PREMIUM"] = df["WRITTEN_PREMIUM"].fillna(0.0)
    return df


def main() -> None:
    # basis_premium.py: the Cape Cod rate is claims per riyal of FULL premium on both bases, so the claims still to
    # come do not depend on how premium is shown; ELR / ECR are per riyal of full premium
    basis_premium.full_view()
    cutoff, cur_year = current_year()
    paths = {c: S.raw_dir / f"{n}.parquet" for c, (n, _) in TRIANGLES.items()} if S.raw_dir else {}
    developed = bool(paths) and all(p.exists() for p in paths.values())
    last_q = valuation_quarter(cutoff) if developed else None
    ep, rec = load(last_q)
    shares = ({c: reported_share(pd.read_parquet(paths[c]), TRIANGLES[c][1], last_q) for c in TRIANGLES}
              if developed else None)
    df = ultimates(ep, rec, shares, last_q, cur_year, cutoff)
    large_part(df, cur_year, cutoff)

    df["STILL_TO_COME"] = df["ULTIMATE_CLAIMS"] - df["REPORTED_CLAIMS"]
    df["VALUATION_DATE"] = cutoff.date().isoformat()
    cols = KEYS + ["WRITTEN_PREMIUM", "REPORTED_CLAIMS", "STILL_TO_COME", "ULTIMATE_CLAIMS",
                   "REPORTED_CLAIM_COUNT", "ULTIMATE_CLAIM_COUNT", "SHARE_CLAIMS_COST", "SHARE_CLAIM_COUNT",
                   "ELR", "ECR", "CREDIBILITY_Z", "ULTIMATE_CHAIN_LADDER", "METHOD", "VALUATION_DATE"]
    df = df[cols].sort_values(KEYS).reset_index(drop=True)

    # Checks: reported + still to come = ultimate; ultimate never below reported; nothing lost
    assert np.allclose(df["REPORTED_CLAIMS"] + df["STILL_TO_COME"], df["ULTIMATE_CLAIMS"])
    assert (df["STILL_TO_COME"] >= -1e-6).all(), "ultimate below reported"
    assert abs(df["REPORTED_CLAIMS"].sum() - rec["REPORTED_CLAIMS"].sum()) < 1.0, "recorded claims lost in the join"

    wp = basis_written_premium()
    df = to_basis(df, wp)
    large = S.facts_dir / "fact_claims_large.csv"
    if basis_premium.is_full_view() and large.exists():
        to_basis(basis_premium.read_basis_csv(large), wp).to_csv(large, index=False, encoding="utf-8")
    out = S.facts_dir / "fact_claims_ultimate.csv"
    df.to_csv(out, index=False, encoding="utf-8")
    _log(f"wrote {out.name} ({len(df)} rows)")
    y = df.groupby("POLICY_YEAR")[["WRITTEN_PREMIUM", "REPORTED_CLAIMS", "STILL_TO_COME", "ULTIMATE_CLAIMS"]].sum()
    y["SHARE_RECORDED"] = (df.assign(w=df["WRITTEN_PREMIUM"] * df["SHARE_CLAIMS_COST"]).groupby("POLICY_YEAR")["w"].sum()
                           / y["WRITTEN_PREMIUM"])
    y["LOSS_RATIO"] = y["ULTIMATE_CLAIMS"] / y["WRITTEN_PREMIUM"]
    money = ["WRITTEN_PREMIUM", "REPORTED_CLAIMS", "STILL_TO_COME", "ULTIMATE_CLAIMS"]
    y[money] = y[money] / 1e6
    print(y.round(3).to_string())


if __name__ == "__main__":
    main()
