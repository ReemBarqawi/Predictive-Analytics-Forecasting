"""
check_renewal_endt.py: read-only test of the renewal marker the user pointed to (2026-12-09):
CARCDE.CAR_INS_ENDT with ECAR_ENDT_TYPE = 3 (motor) and FIRCDE.FIR_INS_ENDT (fire / general).
Only totals come back from Oracle or are printed, never policy, customer or vehicle rows.

    .venv/Scripts/python.exe tools/check_renewal_endt.py
    .venv/Scripts/python.exe tools/check_renewal_endt.py --type 3 --from-year 2021

Connection: same as pipeline/00_extract_oracle.py (config.local.toml + AMAN_ORACLE_PASSWORD or the prompt).
Writes <raw_dir>/checks/ (git-ignored):
  renewal_endt_types.csv       by table, policy year, endorsement type and transaction type: rows, policies,
                               and how often the reference / previous-renewal / copy-from fields are filled
  renewal_endt_type_rate.csv   by table, policy year, class: policies, policies with the type, share
  renewal_endt_ref_match.csv   rows of the type whose reference policy number is a policy of the same
                               line in the same or the year before (tells whether it points to the old policy)
  renewal_endt_vs_chassis.csv  motor: per policy year, the type flag against pipeline/renewal_link.py
                               (IS_RENEWAL = continues a car of the same owner; RENEWED = its car renews)
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from settings import S  # noqa: E402
from renewal_link import policy_renewals  # noqa: E402

_spec = importlib.util.spec_from_file_location("extract", ROOT / "pipeline" / "00_extract_oracle.py")
_extract = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_extract)

TABLES = {"motor": ("CARCDE", "CAR_INS_ENDT", "ECAR"), "fire": ("FIRCDE", "FIR_INS_ENDT", "EFIR")}
# Wanted columns by suffix; a missing one is left out of the queries (the two tables differ).
WANT = ["POL_OFFICE", "DEPT_NO", "CLASS_OF_BUSINESS", "POLICY_TYPE", "SOURCE", "POL_NO", "POL_YEAR",
        "ENDT_TYPE", "TRN_TYPE", "ENDT_NO", "REF_POL_NO", "PREV_REN_ID", "COPY_FROM_NO", "ORIGINAL_POL_NO",
        "COMPANY_RENEWAL_FLAG"]


def columns(cur, owner, table, prefix):
    cur.execute("SELECT COLUMN_NAME FROM ALL_TAB_COLUMNS WHERE OWNER = :o AND TABLE_NAME = :t", o=owner, t=table)
    have = {r[0] for r in cur.fetchall()}
    return {w: f"{prefix}_{w}" for w in WANT if f"{prefix}_{w}" in have}


def frame(cur, sql):
    cur.execute(sql)
    return pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])


def filled(c, w):
    return f"SUM(CASE WHEN {c[w]} IS NOT NULL THEN 1 ELSE 0 END)" if w in c else "NULL"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--type", type=int, default=3, help="endorsement type that marks a renewal")
    ap.add_argument("--from-year", type=int, default=2019)
    a = ap.parse_args()
    out = (S.raw_dir or ROOT / "data" / "raw") / "checks"
    out.mkdir(parents=True, exist_ok=True)
    con = _extract.connect()
    cur = con.cursor()
    types, rates, refs, flags = [], [], [], None

    for line, (owner, table, prefix) in TABLES.items():
        c = columns(cur, owner, table, prefix)
        print(f"\n{owner}.{table}: {len(c)} of the wanted columns found ({', '.join(sorted(c))})")
        if "ENDT_TYPE" not in c or "POL_NO" not in c:
            print("  no endorsement type / policy number column: skipped")
            continue
        src = f"{owner}.{table}"
        pkey = " || '-' || ".join(c[w] for w in ["POL_OFFICE", "POL_NO"] if w in c)
        trn = c.get("TRN_TYPE", "NULL")
        cls = c.get("CLASS_OF_BUSINESS", "NULL")
        year = f"{c['POL_YEAR']} >= {a.from_year}"

        # 1. Every endorsement type: what it holds and which link fields it fills
        t = frame(cur, f"""
            SELECT {c['POL_YEAR']} AS POLICY_YEAR, {c['ENDT_TYPE']} AS ENDT_TYPE, {trn} AS TRN_TYPE,
                   COUNT(*) AS N_ROWS, COUNT(DISTINCT {pkey}) AS POLICIES,
                   {filled(c, 'REF_POL_NO')} AS REF_POL_NO_FILLED, {filled(c, 'PREV_REN_ID')} AS PREV_REN_ID_FILLED,
                   {filled(c, 'COPY_FROM_NO')} AS COPY_FROM_FILLED, {filled(c, 'ORIGINAL_POL_NO')} AS ORIGINAL_POL_FILLED
            FROM {src} WHERE {year}
            GROUP BY {c['POL_YEAR']}, {c['ENDT_TYPE']}, {trn}""")
        types.append(t.assign(LINE=line))
        by_type = t.groupby("ENDT_TYPE")[["N_ROWS", "POLICIES", "REF_POL_NO_FILLED", "PREV_REN_ID_FILLED"]].sum()
        print("  by endorsement type (all years):\n" + by_type.to_string())

        # 2. Share of each year's policies (by class) that carry the type
        r = frame(cur, f"""
            SELECT {c['POL_YEAR']} AS POLICY_YEAR, {cls} AS CLASS_CODE, COUNT(DISTINCT {pkey}) AS POLICIES,
                   COUNT(DISTINCT CASE WHEN {c['ENDT_TYPE']} = {a.type} THEN {pkey} END) AS WITH_TYPE
            FROM {src} WHERE {year}
            GROUP BY {c['POL_YEAR']}, {cls}""")
        r["SHARE"] = r["WITH_TYPE"] / r["POLICIES"]
        rates.append(r.assign(LINE=line))
        y = r.groupby("POLICY_YEAR")[["POLICIES", "WITH_TYPE"]].sum()
        y["SHARE"] = (y["WITH_TYPE"] / y["POLICIES"]).round(4)
        print(f"  policies with type {a.type}, by year:\n" + y.to_string())

        # 3. Does the reference policy number point at an earlier policy of the same line?
        if "REF_POL_NO" in c:
            f = frame(cur, f"""
                WITH t AS (SELECT DISTINCT {c['POL_YEAR']} AS PY, {c['REF_POL_NO']} AS REF
                           FROM {src} WHERE {year} AND {c['ENDT_TYPE']} = {a.type} AND {c['REF_POL_NO']} IS NOT NULL),
                     p AS (SELECT DISTINCT {c['POL_YEAR']} AS PY, {c['POL_NO']} AS NO FROM {src} WHERE {c['POL_YEAR']} >= {a.from_year - 1})
                SELECT t.PY AS POLICY_YEAR, COUNT(*) AS REFS,
                       SUM(CASE WHEN EXISTS (SELECT 1 FROM p WHERE p.NO = t.REF AND p.PY = t.PY - 1) THEN 1 ELSE 0 END) AS IS_POLICY_YEAR_BEFORE,
                       SUM(CASE WHEN EXISTS (SELECT 1 FROM p WHERE p.NO = t.REF AND p.PY = t.PY) THEN 1 ELSE 0 END) AS IS_POLICY_SAME_YEAR
                FROM t GROUP BY t.PY""")
            refs.append(f.assign(LINE=line))
            print("  reference policy numbers of that type:\n" + f.sort_values("POLICY_YEAR").to_string(index=False))

        # 4. Motor: the type flag per policy (pipeline key) against the chassis link
        if line == "motor" and all(w in c for w in ["DEPT_NO", "CLASS_OF_BUSINESS", "POLICY_TYPE", "SOURCE"]):
            key = " || '-' || ".join(c[w] for w in ["POL_OFFICE", "DEPT_NO", "CLASS_OF_BUSINESS", "POLICY_TYPE",
                                                     "SOURCE", "POL_NO"])
            flags = frame(cur, f"""
                SELECT {key} AS POLICY_NO, {c['POL_YEAR']} AS POLICY_YEAR,
                       MAX(CASE WHEN {c['ENDT_TYPE']} = {a.type} THEN 1 ELSE 0 END) AS HAS_TYPE
                FROM {src} WHERE {year}
                GROUP BY {key}, {c['POL_YEAR']}""")
    con.close()

    if types:
        pd.concat(types).to_csv(out / "renewal_endt_types.csv", index=False)
        pd.concat(rates).to_csv(out / "renewal_endt_type_rate.csv", index=False)
    if refs:
        pd.concat(refs).to_csv(out / "renewal_endt_ref_match.csv", index=False)
    veh = (S.raw_dir or ROOT / "data" / "raw") / "vehicles.parquet"
    if flags is not None and veh.exists():
        v = pd.read_parquet(veh, columns=["VEHICLE_ID", "POLICY_NO", "POLICY_YEAR", "COVER_START", "COVER_END",
                                          "GROSS_PREMIUM", "DRIVER_AGE"])
        pol = policy_renewals(v)[["POLICY_NO", "POLICY_YEAR", "IS_RENEWAL", "RENEWED"]]
        pol = pol.astype({"POLICY_NO": str, "POLICY_YEAR": "int64"})
        pol = pol[pol["POLICY_YEAR"] >= a.from_year]
        flags = flags.astype({"POLICY_NO": str, "POLICY_YEAR": "int64"})
        m = pol.merge(flags, on=["POLICY_NO", "POLICY_YEAR"], how="outer", indicator=True)
        m["HAS_TYPE"] = m["HAS_TYPE"].fillna(0).astype(int)
        g = m.groupby("POLICY_YEAR").agg(
            POLICIES_ENDT=("HAS_TYPE", lambda s: int((m.loc[s.index, "_merge"] != "left_only").sum())),
            POLICIES_VEHICLES=("IS_RENEWAL", "count"),
            MATCHED=("_merge", lambda s: int((s == "both").sum())),
            WITH_TYPE=("HAS_TYPE", "sum"),
            CHASSIS_IS_RENEWAL=("IS_RENEWAL", "sum"),
            BOTH=("HAS_TYPE", lambda s: int(((s == 1) & (m.loc[s.index, "IS_RENEWAL"] == 1)).sum())),
            TYPE_ONLY=("HAS_TYPE", lambda s: int(((s == 1) & (m.loc[s.index, "IS_RENEWAL"] != 1)).sum())),
            CHASSIS_ONLY=("HAS_TYPE", lambda s: int(((s == 0) & (m.loc[s.index, "IS_RENEWAL"] == 1)).sum())),
            TYPE_AND_CAR_RENEWS=("HAS_TYPE", lambda s: int(((s == 1) & (m.loc[s.index, "RENEWED"] == 1)).sum())))
        g.to_csv(out / "renewal_endt_vs_chassis.csv")
        print(f"\nMotor: type {a.type} against the chassis link (pipeline/renewal_link.py), per policy:\n" + g.to_string())
    print(f"\nWritten to {out}")


if __name__ == "__main__":
    main()
