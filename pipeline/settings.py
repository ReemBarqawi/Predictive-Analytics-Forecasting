"""
settings.py — one place where every pipeline step gets its folders and settings.

Reads config.toml (committed defaults) and config.local.toml (git-ignored, per machine),
then picks the profile for the active data source. The source comes from, in order:
the AMAN_SOURCE environment variable (set by run_all.py --source), else [run] source.

Usage inside a step:
    from settings import S
    S.facts_dir / "fact_policy.csv"
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ("synthetic", "oracle")


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_config() -> dict:
    cfg = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
    # AMAN_LOCAL_CONFIG points at another local file (used by tests); default config.local.toml
    local = Path(os.environ.get("AMAN_LOCAL_CONFIG") or ROOT / "config.local.toml")
    if local.exists():
        cfg = _merge(cfg, tomllib.loads(local.read_text(encoding="utf-8")))
    return cfg


def _path(p: str) -> Path:
    q = Path(p)
    return q if q.is_absolute() else ROOT / q


@dataclass(frozen=True)
class Settings:
    source: str
    output_root: Path
    facts_dir: Path
    dims_dir: Path
    models_dir: Path
    reports_dir: Path
    raw_dir: Path | None
    motor_classes: list[str]
    config: dict
    # The company's own input files (saved What-Ifs, PTP actions, plan picks): the live output folder, shared by
    # both result bases (pipeline/bases.py), so a basis run reads the same inputs.
    input_root: Path | None = None

    def ensure_dirs(self) -> None:
        for d in (self.facts_dir, self.dims_dir, self.models_dir, self.reports_dir, self.raw_dir):
            if d is not None:
                d.mkdir(parents=True, exist_ok=True)


# UW-02: the company's thresholds and settings in DSSCDE.DSS_CONFIG (sql/dss_config.sql, extracted by step 00 to
# <raw_dir>/dss_config.parquet). On an oracle run with that extract, these rows replace the config.toml values below,
# so every step reads them through S.config unchanged. CF_LOB empty = the company value; a CF_LOB row is a line of
# business's own value (read and checked by step 23, not applied yet: every step uses the company value).
#   name: (kind, config section, config key)   kind: ratio 0-1 | flag 0/1 | number > 0
DSS_CONFIG = {
    "TARGET_COMBINED_RATIO":     ("ratio", "business", "target_combined_ratio"),
    "RETENTION_FLOOR":           ("ratio", "optimizer", "retention_floor"),
    "PORTFOLIO_RETENTION_FLOOR": ("ratio", "optimizer", "portfolio_retention_floor"),
    "INCLUDE_COMMISSION":        ("flag", "business", "premium_basis"),
    "INCLUDE_GENERAL_EXPENSES":  ("flag", "business", "include_admin"),
    "GENERAL_EXPENSE_RATE":      ("ratio", "business", "admin_expense_rate"),
    # 2026-12-14: % of renewing customers lost when the price rises 10% (2.96 = 2.96%)
    "SENSITIVITY_LOW":           ("percent", "optimizer.sensitivity_cases", "low"),
    "SENSITIVITY_BASE":          ("percent", "optimizer.sensitivity_cases", "base"),
    "SENSITIVITY_HIGH":          ("percent", "optimizer.sensitivity_cases", "high"),
    # UW-04 2026-12-20: Path to Profitability, the largest change ONE company action may count, per item, in percent
    # (10 = an action counts at most -10.00% / +10.00%; 100 = no cap). Larger sizes are counted at the cap and the
    # page shows the uncapped result beside it. Optional: with no row, config.toml [portfolio_plan.action_caps].
    "PTP_CAP_FREQUENCY":         ("cap", "portfolio_plan.action_caps", "frequency"),
    "PTP_CAP_SEVERITY":          ("cap", "portfolio_plan.action_caps", "severity"),
    "PTP_CAP_VOLUME":            ("cap", "portfolio_plan.action_caps", "volume"),
    "PTP_CAP_EXPENSE":           ("cap", "portfolio_plan.action_caps", "expense"),
}
COMPANY_ONLY = ("INCLUDE_COMMISSION", "INCLUDE_GENERAL_EXPENSES")   # all in or all out for the whole company
OPTIONAL = ("PTP_CAP_FREQUENCY", "PTP_CAP_SEVERITY", "PTP_CAP_VOLUME", "PTP_CAP_EXPENSE")   # no row = config.toml


def read_dss_config(path: Path):
    """The DSS_CONFIG extract, checked. Returns (company values {name: value or None}, line-of-business rows,
    unknown names). Stops the run on a value no step can use, naming the row to fix."""
    import math
    import pandas as pd
    df = pd.read_parquet(path)
    df.columns = [c.upper() for c in df.columns]
    df["CF_NAME"] = df["CF_NAME"].astype("string").str.strip().str.upper()
    df["CF_LOB"] = df["CF_LOB"].astype("string").str.strip().replace("", pd.NA)

    def stop(msg):
        raise SystemExit(f"DSSCDE.DSS_CONFIG: {msg} Fix the row, then run step 00 again "
                         "(python pipeline/00_extract_oracle.py --only dss_config).")

    dup = df[df.duplicated(["CF_NAME", "CF_LOB"], keep=False)]
    if len(dup):
        stop(f"{dup['CF_NAME'].iloc[0]} has more than one row for the same line of business "
             f"(CF_KEY {', '.join(str(k) for k in dup['CF_KEY'])}).")
    for _, r in df[df["CF_NAME"].isin(list(DSS_CONFIG))].iterrows():
        name, kind, v = r["CF_NAME"], DSS_CONFIG[r["CF_NAME"]][0], r["CF_VALUE"]
        where = f"{name} (CF_KEY {r['CF_KEY']}{', ' + r['CF_LOB'] if pd.notna(r['CF_LOB']) else ''}) = {v}:"
        if pd.notna(r["CF_LOB"]) and name in COMPANY_ONLY:
            stop(f"{where} this setting is for the whole company; leave CF_LOB empty.")
        if v is None or (isinstance(v, float) and math.isnan(v)):
            if name != "GENERAL_EXPENSE_RATE":
                stop(f"{name} (CF_KEY {r['CF_KEY']}) has no value.")
            continue
        v = float(v)
        if kind == "ratio" and not 0 <= v <= 1:
            stop(f"{where} enter a ratio as a decimal between 0 and 1 (30% = 0.30).")
        if kind == "ratio" and v == 0 and name != "GENERAL_EXPENSE_RATE":
            stop(f"{where} must be above 0.")
        if kind == "flag" and v not in (0, 1):
            stop(f"{where} use 1 (on) or 0 (off).")
        if kind == "percent" and not 0 < v < 100:
            stop(f"{where} enter a percent above 0 and below 100 (5% = 5).")
        if kind == "cap" and not 0 < v <= 100:
            stop(f"{where} enter a percent above 0 and up to 100 (10% = 10; 100 = no cap).")
    company = df[df["CF_LOB"].isna()].set_index("CF_NAME")["CF_VALUE"]
    missing = [n for n in DSS_CONFIG if n not in company.index and n not in OPTIONAL]
    if missing:
        stop(f"no company row (CF_LOB empty) for {', '.join(missing)}; sql/config/dss_config_load.sql adds them.")
    values = {n: (None if n not in company.index or pd.isna(company[n]) else float(company[n])) for n in DSS_CONFIG}
    # GENERAL_EXPENSE_RATE empty = 0 (user 2026-12-16): the combined basis is built on every run, so it must not
    # wait for a rate; with no rate it holds commission as the only expense.
    if not values["SENSITIVITY_LOW"] <= values["SENSITIVITY_BASE"] <= values["SENSITIVITY_HIGH"]:
        stop("the sensitivities must go LOW <= BASE <= HIGH.")
    lob_rows = df[df["CF_LOB"].notna() & df["CF_NAME"].isin(list(DSS_CONFIG))]
    unknown = sorted(set(df["CF_NAME"].dropna()) - set(DSS_CONFIG))
    return values, lob_rows, unknown


def _apply_dss_config(cfg: dict, values: dict) -> dict:
    """Puts the table's company values where every step already reads them."""
    out = _merge(cfg, {})
    for name, (_, section, key) in DSS_CONFIG.items():
        v = values[name]
        if name in OPTIONAL and v is None:   # no row: keep config.toml
            continue
        if name == "INCLUDE_COMMISSION":
            v = "before_commission" if v == 1 else "after_commission"
        elif name == "INCLUDE_GENERAL_EXPENSES":
            v = v == 1
        elif v is None:          # GENERAL_EXPENSE_RATE left empty: unused while general expenses are off
            v = 0.0
        node = out
        for part in section.split("."):
            node[part] = dict(node.get(part, {}))
            node = node[part]
        node[key] = v
    out["dss_config"] = {"applied": True}
    return out


def get_settings() -> Settings:
    cfg = load_config()
    source = os.environ.get("AMAN_SOURCE") or cfg.get("run", {}).get("source", "synthetic")
    if source not in SOURCES:
        raise SystemExit(f"Unknown data source '{source}'. Use one of: {', '.join(SOURCES)}")
    prof = cfg["profiles"][source]
    if source == "oracle" and "raw_dir" in prof and (_path(prof["raw_dir"]) / "dss_config.parquet").exists():
        cfg = _apply_dss_config(cfg, read_dss_config(_path(prof["raw_dir"]) / "dss_config.parquet")[0])
    root = live = _path(prof["output_root"])
    models_dir, reports_dir = _path(prof["models_dir"]), _path(prof["reports_dir"])
    basis = os.environ.get("AMAN_BASIS")
    if basis:
        # pipeline/bases.py: run_all.py builds both bases; this run works on one, in its own folder
        from bases import basis_settings
        cfg = _merge(cfg, {"business": basis_settings(basis)})
        base_root = root / "bases" / basis

        def _inside(p: Path) -> Path:
            try:
                return base_root / p.relative_to(root)
            except ValueError:
                return base_root / p.name
        models_dir, reports_dir, root = _inside(models_dir), _inside(reports_dir), base_root
    s = Settings(
        source=source,
        output_root=root,
        facts_dir=root / "02_facts",
        dims_dir=root / "03_dims",
        models_dir=models_dir,
        reports_dir=reports_dir,
        raw_dir=_path(prof["raw_dir"]) if "raw_dir" in prof else None,
        motor_classes=list(cfg.get("data", {}).get("motor_classes", [])),
        config=cfg,
        input_root=live,
    )
    s.ensure_dirs()
    return s


S = get_settings()


def valuation_date() -> date:
    """The run's as-of date: [prepare] as_of_date if set, else the data's cut-off, the latest
    accident date in the claims extract (a client backup ends where its data ends, not on the day
    the file was written), else today (synthetic data has no extract)."""
    cfg = S.config.get("prepare", {}).get("as_of_date") or ""
    if cfg:
        return date.fromisoformat(cfg)
    extract = S.raw_dir / "claims.parquet" if S.raw_dir else None
    if extract is not None and extract.exists():
        import pandas as pd
        acc = pd.to_datetime(pd.read_parquet(extract, columns=["ACC_DATE"])["ACC_DATE"], errors="coerce")
        cutoff = acc.max()
        if pd.isna(cutoff):
            raise SystemExit(f"{extract} has no accident dates: cannot tell the data's as-of date. "
                             "Set [prepare] as_of_date in config.toml.")
        return cutoff.date()
    return date.today()


def data_cutoff():
    """The data's cut-off: the latest accident date in fact_claim."""
    import pandas as pd
    acc = pd.read_csv(S.facts_dir / "fact_claim.csv", usecols=["ACC_DATE"], parse_dates=["ACC_DATE"])["ACC_DATE"]
    cutoff = acc.max()
    if pd.isna(cutoff):
        raise SystemExit("fact_claim.csv has no accident dates: cannot tell which year is current.")
    return cutoff


def report_as_of():
    """P1-12: the date the report describes. [report] as_of_date when set (a company keeps a complete year on its
    pages until it chooses to move), else the data's cut-off. Never after the data's cut-off."""
    import pandas as pd
    cutoff = data_cutoff()
    cfg = S.config.get("report", {}).get("as_of_date") or ""
    return min(pd.Timestamp(cfg), cutoff) if cfg else cutoff


def current_year():
    """P1-12: the data cut-off and the current year = the year of the report's as-of date (report_as_of). At a
    mid-year cut (30 June 2026) the current year is 2026 with 6 months known (months_known); the year's result is
    actual so far + the forecast for the rest of it. Every step that reports "the current year" uses this, so
    the pages describe the same book. Returns (data cutoff Timestamp, year)."""
    return data_cutoff(), report_as_of().year


def months_known() -> int:
    """P1-12: complete months of the current year in the data (0-12); the as-of month counts at its last day."""
    a = report_as_of()
    return a.month if a.is_month_end else a.month - 1


def last_full_year() -> int:
    """The last calendar year the data covers to its end (the old current year): for steps that need a whole year."""
    a = report_as_of()
    return a.year if (a.month, a.day) == (12, 31) else a.year - 1


def year_basis() -> str:
    """[report] year_basis: "written_year" or "calendar" (see config.toml)."""
    basis = S.config.get("report", {}).get("year_basis", "calendar")
    if basis not in ("written_year", "calendar"):
        raise SystemExit(f"[report] year_basis = '{basis}': use written_year or calendar")
    return basis


def premium_after_commission() -> bool:
    """[business] premium_basis: "before_commission" (default; commission is an expense) or "after_commission"
    (steps 01 and 20 take the commission off every policy's premium, so it is not deducted again)."""
    basis = S.config.get("business", {}).get("premium_basis", "before_commission")
    if basis not in ("before_commission", "after_commission"):
        raise SystemExit(f"[business] premium_basis = '{basis}': use before_commission or after_commission")
    return basis == "after_commission"


def include_admin() -> bool:
    """[business] include_admin (manager rule 2026-11-26, all in or all out): true = the assumed admin expense
    ([business] admin_expense_rate of the premium) is deducted in every result, ratio, price and alert; false = it is
    deducted and shown nowhere. Default false (user 2026-12-02): nothing assumed until the company turns it on."""
    value = S.config.get("business", {}).get("include_admin", False)
    if not isinstance(value, bool):
        raise SystemExit(f"[business] include_admin = '{value}': use true or false")
    return value


def admin_rate() -> float:
    """The admin expense rate every step uses: [business] admin_expense_rate when include_admin, else 0."""
    return float(S.config["business"]["admin_expense_rate"]) if include_admin() else 0.0


def safe_zone_status(cr, target: float | None = None):
    """SAFE_ZONE_STATUS from the combined ratio (user 2026-12-13: the colours follow the target, no bands of their
    own): Green = on target (up to the target), Yellow = profitable but above target (up to 100%, break-even, the
    same for every company), Red = losing money (above 100%). No combined ratio (no premium) = "No premium"."""
    import numpy as np
    t = float(S.config["business"]["target_combined_ratio"] if target is None else target)
    return np.select([cr <= t, cr <= 1.0, cr > 1.0], ["Green", "Yellow", "Red"], default="No premium")


def company_renewal_rate() -> float:
    """2026-12-14: the renewal rate a segment or book without its own measured rate falls back to: the company's own
    measured rate, renewed / expiring over every segment of every book that has one (step 17 motor, step 24 other
    lines). Replaces the typed [optimizer] baseline_renewal
    (90%). Stops when no book's renewal could be measured: renewal must come from the data."""
    import pandas as pd
    parts = [pd.read_csv(f, usecols=["EXPIRING", "RENEWED"])
             for f in (S.facts_dir / "fact_renewal_rates.csv", S.facts_dir / "fact_line_renewal_rates.csv") if f.exists()]
    t = pd.concat(parts) if parts else pd.DataFrame(columns=["EXPIRING", "RENEWED"])
    if t["EXPIRING"].sum() <= 0:
        raise SystemExit("No measured renewal rate in any book (steps 17 / 24 found no renewals): renewal cannot be "
                         "assumed. Check the vehicle link (sql/vehicles) and CLIENT_NO in sql/lines_policies.sql.")
    return float(t["RENEWED"].sum() / t["EXPIRING"].sum())


def commission_expense(commission):
    """The part of a commission amount or rate that is deducted as an expense: all of it when the premium is before
    commission, none when the premium is already after it. The COMMISSION columns always hold the commission itself."""
    return commission * (0.0 if premium_after_commission() else 1.0)


def expected_claims_basis() -> str:
    """[pricing] expected_claims: "experience" or "model" (see config.toml)."""
    basis = S.config.get("pricing", {}).get("expected_claims", "model")
    if basis not in ("experience", "model"):
        raise SystemExit(f"[pricing] expected_claims = '{basis}': use experience or model")
    return basis


def is_motor(series):
    """Boolean mask for motor business; keeps every row when no class list is configured."""
    return series.isin(S.motor_classes) if S.motor_classes else series.notna() | series.isna()


# Rating factors known at quote time (no target leakage), used by every pricing GLM.
GENERAL_RATING_FACTORS = ["POLICY_TYPE_DESC", "CLASS_DESC", "SOURCE_DESC", "ZONE", "SUM_INSURED_BAND"]
# Protected factors: in pricing only when [pricing] in config.toml switches them on.
PROTECTED_RATING_FACTORS = {"use_gender": "GENDER", "use_nationality": "NATIONALITY"}


# Vehicle rating factors (plan D1-D2), built by step 01 from sql/vehicles.sql. Used only when step 04's
# backtest finds they improve the GLMs (fact_rating_factors.csv).
# CLASS_OF_USE is built but not rated on: one code covers 99% of policies, so its other levels are
# too thin and the fit ran unstable (relativities 0.04 / 10 against a rare baseline, 2026-11-12).
VEHICLE_RATING_FACTORS = ["VEHICLE_AGE_BAND", "DRIVER_AGE_BAND", "PRIOR_CLAIMS"]


def pricing_features(vehicle: bool | None = None) -> list[str]:
    """General rating factors, each protected factor the manager has allowed, and the vehicle factors
    when `vehicle` is True, or (None) when step 04 chose them (fact_rating_factors.csv)."""
    cfg = S.config.get("pricing", {})
    base = GENERAL_RATING_FACTORS + [col for key, col in PROTECTED_RATING_FACTORS.items() if cfg.get(key)]
    if vehicle is None:
        path = S.facts_dir / "fact_rating_factors.csv"
        if path.exists():
            import pandas as pd
            r = pd.read_csv(path)
            vehicle = bool(r.loc[r["CHOSEN"], "FACTOR_SET"].eq("general + vehicle").any())
        else:
            vehicle = False
    return base + (VEHICLE_RATING_FACTORS if vehicle else [])


# Plan H4: interactions step 04 may test, as named forms of the GLM (a method list, not a company setting:
# each is kept only when the policy-level test says it ranks better). Main effects only = no pairs.
GLM_FORMS = {"main effects": [], "+ policy type x sum insured": [["POLICY_TYPE_DESC", "SUM_INSURED_BAND"]]}


def pricing_interactions() -> list[list[str]]:
    """The factor pairs step 04 chose (fact_glm_form.csv); none when it has not run or chose main effects.
    A pair whose factors are not both rated on (e.g. a company without sum-insured bands) is left out."""
    path = S.facts_dir / "fact_glm_form.csv"
    if not path.exists():
        return []
    import pandas as pd
    r = pd.read_csv(path)
    chosen = r.loc[r["CHOSEN"], "FORM"]
    pairs = GLM_FORMS.get(chosen.iloc[0], []) if len(chosen) else []
    rated = set(pricing_features())
    return [p for p in pairs if set(p) <= rated]
