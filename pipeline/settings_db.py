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
    RUN_BY         NVARCHAR(200) NOT NULL DEFAULT SUSER_SNAME());""")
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


def last_run(conn) -> tuple[datetime | None, str | None]:
    row = conn.execute("SELECT TOP 1 STARTED_AT, STATUS FROM dbo.RunLog ORDER BY RUN_ID DESC").fetchone()
    return (row[0], row[1]) if row else (None, None)
