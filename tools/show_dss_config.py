"""Show the columns and rows of DSSCDE.DSS_CONFIG (read only).

usage: .venv/Scripts/python.exe tools/show_dss_config.py [--user DSSCDE] [--dsn host:port/service]
--user / --dsn default to [oracle] in config.local.toml (the DTWCDE login).
DSS_CONFIG lives in the DSSCDE schema, so sign in as a user that can see it.
Always asks for the password. Writes nothing to the database.
"""
import argparse
import getpass
import sys
from pathlib import Path

import oracledb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from settings import S  # noqa: E402

ora = S.config.get("oracle", {})
ap = argparse.ArgumentParser()
ap.add_argument("--user", default=(ora.get("user") or "").strip())
ap.add_argument("--dsn", default=(ora.get("dsn") or "").strip())
a = ap.parse_args()
try:
    con = oracledb.connect(user=a.user, dsn=a.dsn,
                           password=getpass.getpass(f"Oracle password for {a.user}: "))
except oracledb.Error as e:
    sys.exit(f"Could not connect: {e}")
cur = con.cursor()

print("\nColumns of DSSCDE.DSS_CONFIG")
cur.execute("""SELECT column_name, data_type, data_length, data_precision, data_scale, nullable
               FROM all_tab_columns
               WHERE owner = 'DSSCDE' AND table_name = 'DSS_CONFIG'
               ORDER BY column_id""")
cols = cur.fetchall()
if not cols:
    sys.exit("Table not found, or this user cannot see it.")
for name, typ, length, prec, scale, nullable in cols:
    size = f"({prec},{scale})" if prec is not None else (f"({length})" if typ in ("VARCHAR2", "CHAR", "NVARCHAR2") else "")
    print(f"  {name:<30} {typ}{size:<12} {'NULL' if nullable == 'Y' else 'NOT NULL'}")

cur.execute("SELECT * FROM DSSCDE.DSS_CONFIG")
rows = cur.fetchall()
print(f"\nRows: {len(rows)}")
names = [d[0] for d in cur.description]
for r in rows[:50]:
    print("  " + " | ".join(f"{n}={v}" for n, v in zip(names, r)))
con.close()
