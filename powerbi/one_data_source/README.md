# One data source for the report (2026-12-03)

**Why:** Report Server counts every CSV path as its own data source, so the report needed 28 saved sign-ins before
it could refresh by itself. Reading every file through one folder connection (`Folder.Contents(DataFolder)`) makes
it **one** data source, **one** sign-in. Same files, same columns, same types: only how a file is opened changes.
This is what lets Report Server refresh the report after scenarios are saved (manual "Update report").

Files here:
- `DataFile.m`: the shared function every query calls.
- `queries/<table>.m`: the full new text of each of the 34 queries (generated from the open Desktop model on
  2026-12-03): `File.Contents(DataFolder & "...")` became `DataFile("...")`; `dim_scenario` also lost its fixed
  `C:\Users\...` path and now uses DataFolder like the others.

Do it in Power BI Desktop (not through XMLA: changing M there desyncs Power Query).

**Network path needed (found 2026-12-03).** Report Server refuses scheduled/on-request refresh for files on a local
path ("Scheduled data refresh is unavailable for files not mapped to a network drive path"). So `DataFolder` must be a
UNC path. On this laptop: share the data folder once, read-only (an IT-type change, the user's call):

    New-SmbShare -Name AmanData -Path "C:\Users\rbarqawi\Projects\Predictive-Analytics-Forecasting\data\real" -ReadAccess "OPTIMIZA\rbarqawi"

(PowerShell as administrator), then set the `DataFolder` parameter to `\\JO03MW704\AmanData\` (step 2b below). A
client install points `DataFolder` at its own share.

Demo shortcut used on this laptop (2026-12-03, creating the share was refused from a non-elevated window): Windows'
built-in admin share reaches the same folder, no share to create:
`\\JO03MW704\C$\Users\rbarqawi\Projects\Predictive-Analytics-Forecasting\data\real\` (tested: readable). It works only
for an administrator's sign-in; a client install uses a proper read-only share.

## Steps in Power BI Desktop (`Desktop\clean model.pbix`)

1. **Transform data** (opens Power Query).
2. **Add the function:** Home > New Source > Blank Query. Rename it exactly `DataFile`. Advanced Editor: select all,
   paste the whole of `DataFile.m`, Done.
2b. **DataFolder parameter:** click `DataFolder` in the query list, set Current Value to the network path with the
   final backslash: `\\JO03MW704\AmanData\` (share) or, on this laptop,
   `\\JO03MW704\C$\Users\rbarqawi\Projects\Predictive-Analytics-Forecasting\data\real\`.
3. **Each of the 34 queries** (names = the files in `queries/`): click the query > Advanced Editor > select all >
   paste the whole matching `queries/<name>.m` > Done. Tip: Advanced Editor also has find & replace (Ctrl+H):
   replace `File.Contents(DataFolder & ` with `DataFile(` gives the same result in most queries; `dim_scenario` needs
   the pasted file (its path was fixed).
4. If Power Query asks about privacy levels or credentials for the folder: Windows / Organizational.
5. **Close & Apply.** Then tell Claude: it compares every table's row count with the ones taken before the change.
6. **Save**, then **publish** to Report Server replacing `/clean model`.
7. **Report Server portal** (`http://jo03mw704/AmanReports`): clean model > ... > Manage > Data sources. There should
   now be **one** data source (the data folder). Choose "Use the following credentials", type Windows user name and
   password, your `OPTIMIZA\...` account, **Save**.
8. Tell Claude: it creates the refresh plan (`tools/setup_report_server_refresh.ps1 -PlanOnly`), runs a refresh and
   times it (`tools/refresh_scenarios_server.ps1`).

## Found while doing it (2026-12-03)

- **Formula firewall.** Report Server enforces Power Query's privacy check strictly: a query that opens a file must not
  also use another query. fact_earned_premium, fact_forecast_seasonal and fact_segment_performance used the
  `dim_report_window` query for the year range; they now read `03_dims\dim_report_window.csv` through `DataFile`
  themselves (same values). Keep it that way: a new query that needs another query's result must not open a file.
- **SQL Agent required.** Refresh plans (scheduled or "refresh now") need SQL Server Agent on the instance that holds
  the report server database. SQL Server Express has no Agent. On this laptop Report Server was moved to a new
  database on SQL Server 2025 Standard Developer (default instance, Agent automatic, max memory 2 GB).
- **Timing.** First successful server refresh of the whole model: 76 s (15:19, 2026-12-03, laptop JO03MW704).
- If Desktop was opened from Report Server, **Save uploads to the server**. The data-source sign-in survives a re-save.

## Product note

A client install sets the `DataFolder` parameter to its data folder and enters one sign-in. When the report later
reads the product database (APEX), the same idea holds: one connection, one sign-in.
