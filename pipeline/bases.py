"""
bases.py — the two result bases (user 2026-12-16): every oracle run builds both, so changing the company's
INCLUDE_COMMISSION / INCLUDE_GENERAL_EXPENSES flags needs no pipeline run, only switch_basis.py and a refresh.

    loss      premium after commission, no general expenses       (both flags 0)  -> Loss Ratio
    combined  full premium, commission + general expenses as costs (both flags 1)  -> Combined Ratio
              (GENERAL_EXPENSE_RATE empty = 0, user 2026-12-16)

Each basis has its own complete result folder, <output_root>/bases/<basis>/ (02_facts, 03_dims, models,
reports). The live folder Power BI reads (<output_root>/02_facts, ...) holds hard links to the files of the
basis the flags choose: switching re-links them in seconds and takes no extra disk space.
A step reads the basis from AMAN_BASIS (set by run_all.py); without it a step works in the live folder.
"""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

BASES = ("loss", "combined")
READY = "BASIS_READY.txt"          # written when the basis passed the reconcile gate (step 13)
# Steps whose results are the same on both bases (no premium, commission or expense in them): run once, on the
# chosen basis, and copied to the other. Every other step runs on both.
SHARED_STEPS = {0, 23, 4, 2}


def basis_settings(basis: str) -> dict:
    """The [business] values a basis stands for."""
    if basis not in BASES:
        raise SystemExit(f"AMAN_BASIS = '{basis}': use {' or '.join(BASES)}")
    return {"premium_basis": "after_commission" if basis == "loss" else "before_commission",
            "include_admin": basis == "combined"}


def basis_of(business: dict) -> str | None:
    """The basis the company's settings choose; None when they are mixed (one flag on, one off)."""
    after = business.get("premium_basis", "before_commission") == "after_commission"
    admin = bool(business.get("include_admin", False))
    if after and not admin:
        return "loss"
    if not after and admin:
        return "combined"
    return None


def chosen_basis() -> str:
    """Reads the flags afresh (DSS_CONFIG extract, else config.toml) and returns the basis; stops on mixed flags."""
    from settings import get_settings
    saved = os.environ.pop("AMAN_BASIS", None)
    try:
        business = get_settings().config["business"]
    finally:
        if saved is not None:
            os.environ["AMAN_BASIS"] = saved
    basis = basis_of(business)
    if basis is None:
        raise SystemExit("DSSCDE.DSS_CONFIG: INCLUDE_COMMISSION and INCLUDE_GENERAL_EXPENSES must be equal "
                         "(both 1 = combined ratio, both 0 = loss ratio): the manager's all-in or all-out rule.")
    return basis


def live_root() -> Path:
    from settings import get_settings
    saved = os.environ.pop("AMAN_BASIS", None)
    try:
        return get_settings().output_root
    finally:
        if saved is not None:
            os.environ["AMAN_BASIS"] = saved


def root(basis: str) -> Path:
    return live_root() / "bases" / basis


def _files(folder: Path):
    return [f for f in folder.rglob("*") if f.is_file() and f.name != READY]


def _live_files(live: Path):
    """The live result files: everything under the live folder except the bases and the backups."""
    skip = {"bases", "backups"}
    return [f for f in live.rglob("*") if f.is_file() and f.relative_to(live).parts[0] not in skip
            and len(f.relative_to(live).parts) > 1]


def is_ready(basis: str) -> bool:
    return (root(basis) / READY).exists()


def clear_ready(basis: str) -> None:
    (root(basis) / READY).unlink(missing_ok=True)


def mark_ready(basis: str) -> None:
    (root(basis) / READY).write_text(f"passed the reconcile gate {time.strftime('%Y-%m-%d %H:%M:%S')}\n",
                                     encoding="utf-8")


def has_results(basis: str) -> bool:
    """The basis folder holds result files (settings.py creates the empty folders, so existence is not enough)."""
    return root(basis).exists() and bool(_files(root(basis)))


def bootstrap(basis: str) -> bool:
    """First run: a basis folder with no results yet starts as a copy of the live folder, so a partial
    run has the other steps' results. Returns True when it was created."""
    r = root(basis)
    if has_results(basis):
        return False
    live = live_root()
    for f in _live_files(live):
        dest = r / f.relative_to(live)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)
    r.mkdir(parents=True, exist_ok=True)
    return True


def copy_all(src: str, dst: str) -> None:
    """dst becomes a full, independent copy of src (real copies: the two bases never share a file)."""
    s, d = root(src), root(dst)
    if d.exists():
        shutil.rmtree(d)
    for f in _files(s):
        out = d / f.relative_to(s)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, out)


def mirror(src: str, dst: str, windows: list[tuple[float, float]]) -> int:
    """Copies to dst the files src's shared steps wrote (modified inside one of the windows). Returns the count."""
    s, d, n = root(src), root(dst), 0
    for f in _files(s):
        m = f.stat().st_mtime
        if any(a - 1 <= m <= b + 1 for a, b in windows):
            out = d / f.relative_to(s)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.unlink(missing_ok=True)
            shutil.copy2(f, out)
            n += 1
    return n


def publish(basis: str) -> int:
    """Points the live folder at the basis: each live file becomes a hard link to the basis's file (same disk,
    no copy). Refuses a basis that has not passed the reconcile gate. Returns the number of files linked."""
    if not is_ready(basis):
        raise SystemExit(f"The {basis} basis has no results that passed the reconcile gate yet "
                         f"({root(basis)}). Run: python run_all.py --source oracle --skip-extract")
    live, r, n = live_root(), root(basis), 0
    for f in _files(r):
        dest = live / f.relative_to(r)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            if os.path.samefile(f, dest):
                n += 1
                continue
            try:
                dest.unlink()
            except PermissionError:
                raise SystemExit(f"{dest} is open in another program (Power BI?). Close it and run this again.")
        try:
            os.link(f, dest)
        except OSError:          # another disk: a copy instead of a link
            shutil.copy2(f, dest)
        n += 1
    (live / "ACTIVE_BASIS.txt").write_text(f"{basis}\n", encoding="utf-8")
    return n
