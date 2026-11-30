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

    def ensure_dirs(self) -> None:
        for d in (self.facts_dir, self.dims_dir, self.models_dir, self.reports_dir, self.raw_dir):
            if d is not None:
                d.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    cfg = load_config()
    source = os.environ.get("AMAN_SOURCE") or cfg.get("run", {}).get("source", "synthetic")
    if source not in SOURCES:
        raise SystemExit(f"Unknown data source '{source}'. Use one of: {', '.join(SOURCES)}")
    prof = cfg["profiles"][source]
    root = _path(prof["output_root"])
    s = Settings(
        source=source,
        output_root=root,
        facts_dir=root / "02_facts",
        dims_dir=root / "03_dims",
        models_dir=_path(prof["models_dir"]),
        reports_dir=_path(prof["reports_dir"]),
        raw_dir=_path(prof["raw_dir"]) if "raw_dir" in prof else None,
        motor_classes=list(cfg.get("data", {}).get("motor_classes", [])),
        config=cfg,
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


def current_year():
    """The data cut-off and the current policy year: the last calendar year the claims reach to its
    end (claims to 18 Jan 2025 -> 2024). Every step that reports "the current year" uses this, so
    the dashboard pages describe the same book. Returns (cutoff Timestamp, year)."""
    import pandas as pd
    acc = pd.read_csv(S.facts_dir / "fact_claim.csv", usecols=["ACC_DATE"], parse_dates=["ACC_DATE"])["ACC_DATE"]
    cutoff = acc.max()
    if pd.isna(cutoff):
        raise SystemExit("fact_claim.csv has no accident dates: cannot tell which year is current.")
    return cutoff, cutoff.year if (cutoff.month, cutoff.day) == (12, 31) else cutoff.year - 1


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
