"""
settings_db.py - company settings, alert recipients and run history in a database table
======================================================================================

Settings that managers change (when the pipeline runs, who receives the alerts, when to email) live in
tables, not in files, so changing them needs no code change or redeploy. Today the tables are in the
SQL Server results database ([results_db] in config.local.toml); later the same tables move to the
product's Oracle schema with an APEX screen on top. Nothing else changes when they move.

    dbo.AmanSettings      SETTING_KEY, SETTING_VALUE, DESCRIPTION, UPDATED_BY, UPDATED_AT
    dbo.AlertRecipients   EMAIL, KIND (to | cc | admin), ACTIVE, NOTE, ADDED_BY, ADDED_AT
    dbo.RunLog            RUN_ID, STARTED_AT, FINISHED_AT, TRIGGER_REASON, STATUS, STEPS, MESSAGE
    dbo.Scenarios         saved What-If scenarios: one value per slider, STATUS draft | approved | retired
                          (step 27 reads it; later an APEX page writes it from the What-If page's Save link)
    dbo.ScenarioPresets   step 27's presets ([scenarios] in config.toml), rewritten every run
    dbo.ScenarioRules     step 27's checks: the optimizer's price grid, the sliders' ranges, the price reactions
    dbo.vScenarios        view: presets + saved scenarios that pass the checks (also what APEX can list)
    dbo.ScenarioLinks     step 27: each valid scenario's link to the Power BI report with its values and segment
    dbo.vScenarioList     view: vScenarios + its link; the "Saved Scenarios" paginated report reads it live, so a
                          saved scenario is in the list at once and its link opens the report on it (no refresh)
    dbo.PortfolioPlan     the Portfolio Plan (page P1): VERSION_NO 0 = the company's one draft (every save replaces
                          it), 1, 2, ... = submitted versions; the latest submitted one counts (Path to Profitability)
    dbo.PortfolioPlanPick one row per version and segment the company chose: DECISION keep | optimal | whatif,
                          SCENARIO_KEY the What-If plan (S41) for whatif; segments with no row keep their price

The tables are created on first use. AmanSettings starts with DEFAULTS; a key missing from the table
falls back to its default, so a new setting never breaks an existing install.

Edit them with any SQL tool, e.g. in SQL Server Management Studio:
    UPDATE dbo.AmanSettings SET SETTING_VALUE = 'daily' WHERE SETTING_KEY = 'schedule_frequency';
    INSERT dbo.AlertRecipients (EMAIL, KIND) VALUES ('ceo@company.com', 'to');
    UPDATE dbo.AmanSettings SET SETTING_VALUE = '1' WHERE SETTING_KEY = 'run_now';
"""
from __future__ import annotations

import getpass
from datetime import datetime

from settings import S

# key: (default, description). Values are stored as text.
DEFAULTS = {
    "schedule_frequency": ("manual", "When the pipeline runs by itself: manual | daily | weekly | monthly"),
    "schedule_time":      ("02:00", "Time of day of a scheduled run (HH:MM, server time)"),
    "schedule_weekday":   ("Sun", "Day of a weekly run: Mon Tue Wed Thu Fri Sat Sun"),
    "schedule_monthday":  ("5", "Day of the month of a monthly run (1-28)"),
    "run_now":            ("0", "Set to 1 to run at the next check; the pipeline sets it back to 0"),
    "alerts_email_enabled": ("0", "1 = email the alerts to the recipients after each run that passes the checks"),
    "alerts_email_send_when": ("if_any", "always | if_any (only when there is an alert to act on now) | if_critical"),
    "alerts_email_subject": ("Management alerts: {act_now} to act on now · data to {cutoff}",
                             "Subject. Fields: {act_now} {open} {critical} {warning} {cutoff}"),
}
RECIPIENT_KINDS = ("to", "cc", "admin")


def configured() -> bool:
    return bool(S.config.get("results_db", {}).get("server"))


def connect():
    import pyodbc
    cfg = {"database": "AmanResults", "driver": "ODBC Driver 18 for SQL Server"}
    cfg.update(S.config.get("results_db", {}))
    if not cfg.get("server"):
        raise RuntimeError("[results_db] server is not set in config.local.toml")
    master = pyodbc.connect(f"DRIVER={{{cfg['driver']}}};SERVER={cfg['server']};"
                            "Trusted_Connection=yes;TrustServerCertificate=yes", autocommit=True)
    master.execute(f"IF DB_ID(N'{cfg['database']}') IS NULL CREATE DATABASE [{cfg['database']}]")
    master.close()
    conn = pyodbc.connect(f"DRIVER={{{cfg['driver']}}};SERVER={cfg['server']};DATABASE={cfg['database']};"
                          "Trusted_Connection=yes;TrustServerCertificate=yes", autocommit=True)
    _ensure_tables(conn)
    return conn


def _ensure_tables(conn) -> None:
    conn.execute("""
IF OBJECT_ID(N'dbo.AmanSettings') IS NULL
CREATE TABLE dbo.AmanSettings (
    SETTING_KEY   NVARCHAR(100) NOT NULL PRIMARY KEY,
    SETTING_VALUE NVARCHAR(400) NULL,
    DESCRIPTION   NVARCHAR(400) NULL,
    UPDATED_BY    NVARCHAR(200) NOT NULL DEFAULT SUSER_SNAME(),
    UPDATED_AT    DATETIME2     NOT NULL DEFAULT SYSDATETIME());
IF OBJECT_ID(N'dbo.AlertRecipients') IS NULL
CREATE TABLE dbo.AlertRecipients (
    EMAIL    NVARCHAR(320) NOT NULL,
    KIND     NVARCHAR(10)  NOT NULL DEFAULT 'to' CHECK (KIND IN ('to', 'cc', 'admin')),
    ACTIVE   BIT           NOT NULL DEFAULT 1,
    NOTE     NVARCHAR(400) NULL,
    ADDED_BY NVARCHAR(200) NOT NULL DEFAULT SUSER_SNAME(),
    ADDED_AT DATETIME2     NOT NULL DEFAULT SYSDATETIME(),
    CONSTRAINT PK_AlertRecipients PRIMARY KEY (EMAIL, KIND));
IF OBJECT_ID(N'dbo.RunLog') IS NULL
CREATE TABLE dbo.RunLog (
    RUN_ID         INT IDENTITY(1,1) PRIMARY KEY,
    STARTED_AT     DATETIME2     NOT NULL DEFAULT SYSDATETIME(),
    FINISHED_AT    DATETIME2     NULL,
    TRIGGER_REASON NVARCHAR(100) NULL,
    STATUS         NVARCHAR(100) NOT NULL DEFAULT 'running',
    STEPS          NVARCHAR(200) NULL,
    MESSAGE        NVARCHAR(MAX) NULL,
    RUN_BY         NVARCHAR(200) NOT NULL DEFAULT SUSER_SNAME());
IF OBJECT_ID(N'dbo.Scenarios') IS NULL
CREATE TABLE dbo.Scenarios (
    SCENARIO_ID       INT IDENTITY(1,1) PRIMARY KEY,
    SCENARIO_NAME     NVARCHAR(100) NOT NULL,
    PRICE_CHANGE      DECIMAL(9,4)  NOT NULL DEFAULT 0,
    COMMISSION_CHANGE DECIMAL(9,4)  NOT NULL DEFAULT 0,
    ADMIN_CHANGE      DECIMAL(9,4)  NOT NULL DEFAULT 0,
    NB_GROWTH         DECIMAL(9,4)  NOT NULL DEFAULT 0,
    FREQUENCY_TREND   DECIMAL(9,4)  NOT NULL DEFAULT 0,
    CLAIMS_INFLATION  DECIMAL(9,4)  NOT NULL DEFAULT 0,
    PRICE_CASE        NVARCHAR(20)  NOT NULL DEFAULT 'base',
    SCOPE             NVARCHAR(400) NULL,
    NOTE              NVARCHAR(400) NULL,
    STATUS            NVARCHAR(20)  NOT NULL DEFAULT 'draft' CHECK (STATUS IN ('draft', 'approved', 'retired')),
    SAVED_BY          NVARCHAR(200) NOT NULL DEFAULT SUSER_SNAME(),
    SAVED_AT          DATETIME2     NOT NULL DEFAULT SYSDATETIME());
-- Plans (2026-12-03): a saved row is one save of one selection; rows with the same PLAN_ID make one plan (the plan's
-- id is its first row's SCENARIO_ID). NULL = a plan of its own (rows saved before plans existed).
IF COL_LENGTH(N'dbo.Scenarios', N'PLAN_ID') IS NULL
ALTER TABLE dbo.Scenarios ADD PLAN_ID INT NULL;
-- Per-slider saves (2026-12-06): SET_FIELDS lists the sliders this save sets (comma separated column names); the others
-- keep the plan's values. NULL = every slider (rows saved before). BASE_PLAN_ID: a new plan that starts as a copy of
-- that plan as it was when this plan was made.
IF COL_LENGTH(N'dbo.Scenarios', N'SET_FIELDS') IS NULL
ALTER TABLE dbo.Scenarios ADD SET_FIELDS NVARCHAR(200) NULL;
IF COL_LENGTH(N'dbo.Scenarios', N'BASE_PLAN_ID') IS NULL
ALTER TABLE dbo.Scenarios ADD BASE_PLAN_ID INT NULL;
IF OBJECT_ID(N'dbo.ScenarioPresets') IS NULL
CREATE TABLE dbo.ScenarioPresets (
    SORT              INT           NOT NULL PRIMARY KEY,
    SCENARIO_NAME     NVARCHAR(100) NOT NULL,
    PRICE_CHANGE      FLOAT NOT NULL, COMMISSION_CHANGE FLOAT NOT NULL, ADMIN_CHANGE FLOAT NOT NULL,
    NB_GROWTH         FLOAT NOT NULL, FREQUENCY_TREND FLOAT NOT NULL, CLAIMS_INFLATION FLOAT NOT NULL,
    PRICE_CASE        NVARCHAR(20)  NOT NULL,
    NOTE              NVARCHAR(400) NULL,
    SAVE_URL          NVARCHAR(400) NULL);
IF OBJECT_ID(N'dbo.ScenarioRules') IS NULL
CREATE TABLE dbo.ScenarioRules (
    RULE_KIND NVARCHAR(10) NOT NULL,   -- grid: a price on the optimizer's grid (LO); range: a slider's LO..HI; case: a price reaction
    RULE_NAME NVARCHAR(40) NOT NULL,
    LO FLOAT NULL, HI FLOAT NULL);
IF OBJECT_ID(N'dbo.ScenarioLinks') IS NULL
CREATE TABLE dbo.ScenarioLinks (
    SCENARIO_KEY NVARCHAR(12)   NOT NULL PRIMARY KEY,   -- P<n> preset, S<id> saved (as in vScenarios)
    SEGMENT      NVARCHAR(400)  NULL,                   -- zone | class | type the scenario was made on
    REPORT_LINK  NVARCHAR(4000) NULL);                  -- the report with the scenario's values and segment""")
    # What the report reads (DirectQuery): presets + saved scenarios that pass step 27's checks, in dim_scenario's
    # columns. Retired and invalid rows (e.g. edited by hand off the price grid) never reach the report.
    conn.execute("""EXEC(N'
CREATE OR ALTER VIEW dbo.vScenarios AS
WITH s AS (
    SELECT N''P'' + CAST(SORT AS NVARCHAR(10)) AS SCENARIO_KEY, SCENARIO_NAME AS SCENARIO_LABEL, SCENARIO_NAME,
           N''Preset'' AS KIND, N''approved'' AS STATUS,
           PRICE_CHANGE, COMMISSION_CHANGE, ADMIN_CHANGE, NB_GROWTH, FREQUENCY_TREND, CLAIMS_INFLATION, PRICE_CASE,
           CAST(NULL AS NVARCHAR(400)) AS SCOPE, NOTE, N''config.toml'' AS SAVED_BY,
           CAST(NULL AS NVARCHAR(16)) AS SAVED_AT, SORT
    FROM dbo.ScenarioPresets
    UNION ALL
    SELECT N''S'' + CAST(SCENARIO_ID AS NVARCHAR(10)),
           SCENARIO_NAME + N'' (#'' + CAST(SCENARIO_ID AS NVARCHAR(10))
               + CASE WHEN STATUS <> N''approved'' THEN N'', '' + STATUS ELSE N'''' END + N'')'',
           SCENARIO_NAME, N''Saved'', STATUS,
           CAST(PRICE_CHANGE AS FLOAT), CAST(COMMISSION_CHANGE AS FLOAT), CAST(ADMIN_CHANGE AS FLOAT),
           CAST(NB_GROWTH AS FLOAT), CAST(FREQUENCY_TREND AS FLOAT), CAST(CLAIMS_INFLATION AS FLOAT), PRICE_CASE,
           SCOPE, NOTE, SAVED_BY, CONVERT(NVARCHAR(16), SAVED_AT, 120), 100 + SCENARIO_ID
    FROM dbo.Scenarios WHERE STATUS <> N''retired'')
SELECT s.*, (SELECT MAX(SAVE_URL) FROM dbo.ScenarioPresets) AS SAVE_URL
FROM s
WHERE EXISTS (SELECT 1 FROM dbo.ScenarioRules g WHERE g.RULE_KIND = N''grid'' AND ABS(g.LO - s.PRICE_CHANGE) < 0.000001)
  AND EXISTS (SELECT 1 FROM dbo.ScenarioRules c WHERE c.RULE_KIND = N''case'' AND c.RULE_NAME = s.PRICE_CASE)
  AND NOT EXISTS (SELECT 1 FROM dbo.ScenarioRules r WHERE r.RULE_KIND = N''range'' AND NOT (
        CASE r.RULE_NAME WHEN N''COMMISSION_CHANGE'' THEN s.COMMISSION_CHANGE WHEN N''ADMIN_CHANGE'' THEN s.ADMIN_CHANGE
                         WHEN N''NB_GROWTH'' THEN s.NB_GROWTH WHEN N''FREQUENCY_TREND'' THEN s.FREQUENCY_TREND
                         WHEN N''CLAIMS_INFLATION'' THEN s.CLAIMS_INFLATION END
        BETWEEN r.LO - 0.000000001 AND r.HI + 0.000000001))')""")
    # The Portfolio Plan (2026-12-17): one company draft (VERSION_NO 0) and the submitted versions 1, 2, ...
    conn.execute("""
IF OBJECT_ID(N'dbo.PortfolioPlan') IS NULL
CREATE TABLE dbo.PortfolioPlan (
    VERSION_NO  INT           NOT NULL PRIMARY KEY,
    STATUS      NVARCHAR(20)  NOT NULL CHECK (STATUS IN ('draft', 'submitted')),
    PICKS       INT           NOT NULL DEFAULT 0,
    NOTE        NVARCHAR(400) NULL,
    SAVED_BY    NVARCHAR(200) NOT NULL DEFAULT SUSER_SNAME(),
    SAVED_AT    DATETIME2     NOT NULL DEFAULT SYSDATETIME());
IF OBJECT_ID(N'dbo.PortfolioPlanPick') IS NULL
CREATE TABLE dbo.PortfolioPlanPick (
    VERSION_NO   INT           NOT NULL REFERENCES dbo.PortfolioPlan (VERSION_NO),
    SEGMENT_ID   NVARCHAR(400) NOT NULL,
    DECISION     NVARCHAR(10)  NOT NULL CHECK (DECISION IN ('keep', 'optimal', 'whatif')),
    SCENARIO_KEY NVARCHAR(20)  NULL,
    PRIMARY KEY (VERSION_NO, SEGMENT_ID));""")
    # What the "Saved Scenarios" paginated report reads: the live list + each scenario's report link
    conn.execute("""EXEC(N'
CREATE OR ALTER VIEW dbo.vScenarioList AS
SELECT v.SCENARIO_KEY, v.SCENARIO_NAME, v.KIND, v.STATUS, v.PRICE_CHANGE, v.COMMISSION_CHANGE, v.ADMIN_CHANGE,
       v.NB_GROWTH, v.FREQUENCY_TREND, v.CLAIMS_INFLATION, v.PRICE_CASE, v.NOTE, v.SAVED_BY, v.SAVED_AT, v.SORT,
       COALESCE(l.SEGMENT, v.SCOPE) AS SEGMENT, l.REPORT_LINK
FROM dbo.vScenarios v LEFT JOIN dbo.ScenarioLinks l ON l.SCENARIO_KEY = v.SCENARIO_KEY')""")
    # Stamp who changed a setting and when, also for edits made by hand in a SQL tool
    conn.execute("""
IF OBJECT_ID(N'dbo.trg_AmanSettings_stamp') IS NULL EXEC(N'
CREATE TRIGGER dbo.trg_AmanSettings_stamp ON dbo.AmanSettings AFTER UPDATE AS
BEGIN SET NOCOUNT ON;
  IF TRIGGER_NESTLEVEL() > 1 RETURN;
  UPDATE s SET UPDATED_AT = SYSDATETIME(),
               UPDATED_BY = CASE WHEN UPDATE(UPDATED_BY) THEN i.UPDATED_BY ELSE SUSER_SNAME() END
  FROM dbo.AmanSettings s JOIN inserted i ON i.SETTING_KEY = s.SETTING_KEY;
END')""")
    have = {r[0] for r in conn.execute("SELECT SETTING_KEY FROM dbo.AmanSettings")}
    for key, (value, desc) in DEFAULTS.items():
        if key not in have:
            conn.execute("INSERT dbo.AmanSettings (SETTING_KEY, SETTING_VALUE, DESCRIPTION) VALUES (?, ?, ?)",
                         key, value, desc)


# ---------------------------------------------------------------------
# Reading and writing
# ---------------------------------------------------------------------

def get_settings(conn) -> dict:
    values = {k: v for k, (v, _) in DEFAULTS.items()}
    values.update({k: v for k, v in conn.execute("SELECT SETTING_KEY, SETTING_VALUE FROM dbo.AmanSettings")})
    return values


def set_setting(conn, key: str, value: str) -> None:
    conn.execute("UPDATE dbo.AmanSettings SET SETTING_VALUE = ?, UPDATED_BY = ?, UPDATED_AT = SYSDATETIME() "
                 "WHERE SETTING_KEY = ?", value, f"pipeline ({getpass.getuser()})", key)


def recipients(conn) -> dict[str, list[str]]:
    out = {k: [] for k in RECIPIENT_KINDS}
    for email, kind in conn.execute("SELECT EMAIL, KIND FROM dbo.AlertRecipients WHERE ACTIVE = 1 ORDER BY ADDED_AT"):
        out[kind].append(email.strip())
    return out


def start_run(conn, reason: str, steps: str) -> int:
    return int(conn.execute("INSERT dbo.RunLog (TRIGGER_REASON, STEPS) OUTPUT INSERTED.RUN_ID VALUES (?, ?)",
                            reason, steps).fetchone()[0])


def finish_run(conn, run_id: int, status: str, message: str = "") -> None:
    conn.execute("UPDATE dbo.RunLog SET FINISHED_AT = SYSDATETIME(), STATUS = ?, MESSAGE = ? WHERE RUN_ID = ?",
                 status, message, run_id)


SCENARIO_FIELDS = ["SCENARIO_ID", "SCENARIO_NAME", "PRICE_CHANGE", "COMMISSION_CHANGE", "ADMIN_CHANGE", "NB_GROWTH",
                   "FREQUENCY_TREND", "CLAIMS_INFLATION", "PRICE_CASE", "SCOPE", "NOTE", "PLAN_ID", "SET_FIELDS",
                   "BASE_PLAN_ID", "STATUS", "SAVED_BY", "SAVED_AT"]


def saved_scenarios(conn) -> list[dict]:
    """Saved What-If scenarios (dbo.Scenarios), retired ones left out."""
    rows = conn.execute(f"SELECT {', '.join(SCENARIO_FIELDS)} FROM dbo.Scenarios WHERE STATUS <> 'retired' "
                        "ORDER BY SCENARIO_ID").fetchall()
    return [dict(zip(SCENARIO_FIELDS, r)) for r in rows]


def add_scenario(conn, values: dict) -> int:
    """Adds a saved scenario; values: SCENARIO_NAME and any of the slider columns, SCOPE, NOTE, PLAN_ID, SET_FIELDS,
    BASE_PLAN_ID, STATUS."""
    cols = [c for c in SCENARIO_FIELDS[1:-2] if values.get(c) is not None] + ["SAVED_BY"]
    args = [values[c] for c in cols[:-1]] + [values.get("SAVED_BY") or f"{getpass.getuser()} (command line)"]
    sql = (f"INSERT dbo.Scenarios ({', '.join(cols)}) OUTPUT INSERTED.SCENARIO_ID "
           f"VALUES ({', '.join('?' * len(cols))})")
    return int(conn.execute(sql, *args).fetchone()[0])


def sync_scenario_rules(conn, presets: list[dict], grid: list[float], cases: list[str], ranges: dict,
                        save_url: str) -> None:
    """Writes step 27's presets and checks for dbo.vScenarios (the report reads it with DirectQuery), in one
    transaction so the report never sees an empty list halfway."""
    conn.autocommit = False
    try:
        _sync_scenario_rules(conn, presets, grid, cases, ranges, save_url)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True


def _sync_scenario_rules(conn, presets, grid, cases, ranges, save_url) -> None:
    conn.execute("DELETE dbo.ScenarioPresets; DELETE dbo.ScenarioRules;")
    sliders = ["PRICE_CHANGE", "COMMISSION_CHANGE", "ADMIN_CHANGE", "NB_GROWTH", "FREQUENCY_TREND", "CLAIMS_INFLATION"]
    for p in presets:
        conn.execute("INSERT dbo.ScenarioPresets (SORT, SCENARIO_NAME, " + ", ".join(sliders) +
                     ", PRICE_CASE, NOTE, SAVE_URL) VALUES (" + ", ".join("?" * (len(sliders) + 5)) + ")",
                     p["SORT"], p["SCENARIO_NAME"], *[float(p.get(c) or 0) for c in sliders], p["PRICE_CASE"],
                     p.get("NOTE"), save_url or None)
    for g in grid:
        conn.execute("INSERT dbo.ScenarioRules (RULE_KIND, RULE_NAME, LO) VALUES ('grid', 'PRICE_CHANGE', ?)", g)
    for c in cases:
        conn.execute("INSERT dbo.ScenarioRules (RULE_KIND, RULE_NAME) VALUES ('case', ?)", c)
    for name, (lo, hi) in ranges.items():
        conn.execute("INSERT dbo.ScenarioRules (RULE_KIND, RULE_NAME, LO, HI) VALUES ('range', ?, ?, ?)", name, lo, hi)


def sync_scenario_links(conn, links: list[tuple[str, str, str]]) -> None:
    """Rewrites dbo.ScenarioLinks: (SCENARIO_KEY, SEGMENT, REPORT_LINK) for every scenario step 27 accepts."""
    conn.autocommit = False
    try:
        conn.execute("DELETE dbo.ScenarioLinks")
        for key, segment, link in links:
            conn.execute("INSERT dbo.ScenarioLinks (SCENARIO_KEY, SEGMENT, REPORT_LINK) VALUES (?, ?, ?)",
                         key, segment, link or None)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True


def set_scenario_status(conn, scenario_id: int, status: str) -> None:
    conn.execute("UPDATE dbo.Scenarios SET STATUS = ? WHERE SCENARIO_ID = ?", status, scenario_id)


def last_run(conn) -> tuple[datetime | None, str | None]:
    row = conn.execute("SELECT TOP 1 STARTED_AT, STATUS FROM dbo.RunLog ORDER BY RUN_ID DESC").fetchone()
    return (row[0], row[1]) if row else (None, None)


# ---------------------------------------------------------------------
# The Portfolio Plan (page P1): one draft for the company, submitted versions
# ---------------------------------------------------------------------

def plan_header(conn, version: int) -> dict | None:
    r = conn.execute("SELECT VERSION_NO, STATUS, PICKS, NOTE, SAVED_BY, CONVERT(NVARCHAR(16), SAVED_AT, 120) "
                     "FROM dbo.PortfolioPlan WHERE VERSION_NO = ?", version).fetchone()
    return dict(zip(["VERSION_NO", "STATUS", "PICKS", "NOTE", "SAVED_BY", "SAVED_AT"], r)) if r else None


def plan_picks(conn, version: int) -> dict[str, tuple[str, str]]:
    """segment -> (decision, What-If key) of one version (0 = the draft)."""
    rows = conn.execute("SELECT SEGMENT_ID, DECISION, COALESCE(SCENARIO_KEY, '') FROM dbo.PortfolioPlanPick "
                        "WHERE VERSION_NO = ?", version).fetchall()
    return {sid: (d, k) for sid, d, k in rows}


def latest_submitted(conn) -> int | None:
    v = conn.execute("SELECT MAX(VERSION_NO) FROM dbo.PortfolioPlan WHERE STATUS = 'submitted'").fetchone()[0]
    return int(v) if v is not None else None


def save_plan(conn, picks: dict[str, tuple[str, str]], who: str, note: str = "", submit: bool = False) -> int:
    """Replaces the draft with these picks; with submit, also adds them as the next version. Returns the version
    written (0 = the draft). One transaction: the report never reads half a plan."""
    conn.autocommit = False
    try:
        versions = [0]
        if submit:
            n = conn.execute("SELECT COALESCE(MAX(VERSION_NO), 0) + 1 FROM dbo.PortfolioPlan WITH (UPDLOCK, HOLDLOCK)"
                             ).fetchone()[0]
            versions.append(int(n))
        conn.execute("DELETE dbo.PortfolioPlanPick WHERE VERSION_NO = 0; DELETE dbo.PortfolioPlan WHERE VERSION_NO = 0")
        for v in versions:
            conn.execute("INSERT dbo.PortfolioPlan (VERSION_NO, STATUS, PICKS, NOTE, SAVED_BY) VALUES (?, ?, ?, ?, ?)",
                         v, "draft" if v == 0 else "submitted", len(picks), note or None, who)
            for sid, (d, k) in picks.items():
                conn.execute("INSERT dbo.PortfolioPlanPick (VERSION_NO, SEGMENT_ID, DECISION, SCENARIO_KEY) "
                             "VALUES (?, ?, ?, ?)", v, sid, d, k or None)
        conn.commit()
        return versions[-1]
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
