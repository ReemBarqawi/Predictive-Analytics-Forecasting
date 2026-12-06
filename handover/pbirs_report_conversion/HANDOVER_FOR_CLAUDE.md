# Handover: make Power BI reports open and publish on Power BI Report Server

> **How to use this folder:** open Claude Code in this folder and tell it:
> *"Read HANDOVER_FOR_CLAUDE.md and do it with me for my reports in C:\path\to\reports."*
> It works for **any** `.pbix` report, one at a time or all at once.
>
> Files in this folder:
> | File | What it is |
> |---|---|
> | `HANDOVER_FOR_CLAUDE.md` | this file: the steps, in order |
> | `pbir_to_legacy.py` | converter from the new report format (PBIR) to the classic format Report Server accepts. Python 3.9+, standard library only, nothing to install. Works on any `.pbix`, and on whole folders |
> | `PBIRS_REPORT_FORMAT_GUIDE.md` | full background on the format problem. Where it says `tools/pbir_to_legacy.py`, use `pbir_to_legacy.py` in this folder |

---

## For Claude: what this task is

The user has several reports built in the **regular Power BI Desktop**, connected to the company's Oracle data
warehouse. Each must open in **Power BI Desktop for Report Server** (the "RS" edition) and be published to the
on-prem **Power BI Report Server**. A report can hit up to three blockers. Check each report for all three:

| # | Blocker | How to spot it | Fix | Same for every report? |
|---|---|---|---|---|
| 1 | **PBIR report format.** The regular Desktop saves reports as PBIR; Report Server rejects PBIR | Format check (Step 1) says *PBIR*. Upload fails: *"There was an error uploading your .pbix file…"* | `pbir_to_legacy.py` (Step 4) | **Yes**, fully automatic |
| 2 | **Composite model.** Some tables DirectQuery, some Import (or any Dual table) | Regular Desktop status bar (bottom right) says **Storage Mode: Mixed**. Desktop for Report Server refuses to open the file: *"This file uses a composite model…"* | Make every table the same mode (Step 3) | No: which tables differs per report |
| 3 | **Features newer than Desktop for Report Server.** Visuals show ⊗ / *"Can't display this visual"* | Only visible after opening in Desktop for Report Server (Step 5) | Replace with a classic visual (Step 6) | No: differs per report |

Only blocker 1 is fixed by the script. Blockers 2 and 3 are done by the user in Power BI Desktop, with Claude guiding.

### Rules for Claude

- **Change storage mode only through the Power BI Desktop UI**, never through XMLA, Tabular Editor, TMSL/TMDL
  scripts or a modeling MCP server. Changing it behind Desktop's back leaves Power Query out of step with the
  model, and the file breaks on the next refresh. Reading the model through those tools is fine.
- **Never overwrite an original file.** Work on copies. `pbir_to_legacy.py` never modifies its input.
- **Signing in to the warehouse is the user's job.** Don't type passwords. If Desktop sits on "Working on it" for
  minutes, a sign-in or credentials window may be hidden behind other windows, or Desktop is stuck: ask the user
  to look for it, or close Desktop and reopen the file.
- **One report at a time through Steps 3–7.** Keep a status table (Step 2) so nothing is skipped.
- If a step's result differs from what is written here, stop and tell the user before going on.

---

## Step 0: check the laptop (once)

1. **Both Desktops are installed.**
   - Regular Power BI Desktop (Microsoft Store or powerbi.com).
   - **Power BI Desktop for Report Server, the release that matches the server.** Get it from the server's web
     portal (`http://<server>/reports` → **Download** (top right) → **Power BI Desktop**). It installs to
     `C:\Program Files\Microsoft Power BI Desktop RS\bin\PBIDesktop.exe` and does not replace the regular one.
     Its window title ends in the release name, e.g. *"Power BI Desktop (September 2026)"*.
2. **Switch off PBIR in Desktop for Report Server.** *File → Options and settings → Options → Preview features*:
   untick **Store PBIX reports using enhanced metadata format (PBIR)** and **Store reports using enhanced
   metadata format (PBIR)**. Click OK, then close and reopen Desktop. If you skip this, every save in Desktop
   for Report Server writes PBIR again and no file will publish. Check it again after every Desktop update.
   The regular Desktop does not have these options, so there's nothing to untick there.
3. **Python 3.9+** is installed: `python --version` (or `py --version`).

## Step 1: back up and check every report's format

1. Close all reports in every Desktop.
2. Copy the whole reports folder to a backup folder, e.g. `C:\Reports\backup_<date>`.
3. Check the format of every report in the folder:

```powershell
python -c "import zipfile,sys,pathlib; [print(('PBIR    ' if 'Report/definition/report.json' in n else 'classic ' if 'Report/Layout' in n else 'unknown ') + p.name) for p in pathlib.Path(sys.argv[1]).glob('*.pbix') for n in [zipfile.ZipFile(p).namelist()]]" "C:\path\to\reports"
```

## Step 2: make a status table

Claude keeps this table for the user, one row per report, and updates it as each step is done:

| Report | Format | Storage mode | Tables to change | Converted | Opens in RS | ⊗ visuals fixed | Classic after save | Published | Refresh OK |
|---|---|---|---|---|---|---|---|---|---|

## Step 3: one storage mode per report (regular Power BI Desktop)

Do this for each report whose status bar says **Mixed**. Desktop for Report Server refuses to open a mixed file at
all, so it has to happen in the regular Desktop.

1. Open the report in the **regular** Power BI Desktop. Sign in to the warehouse if asked.
2. Read the status bar (bottom right): **Storage Mode: Import**, **DirectQuery** or **Mixed**.
   - **Import** or **DirectQuery** (all tables the same): no change needed. Go to Step 4.
   - **Mixed**: continue.
3. **File → Save as** → `<report name> - RS.pbix`, so the change is made on a copy.
4. Go to **Model view** (left bar). Click each table; **Properties → Advanced → Storage mode** shows its mode.
   Write down which tables are DirectQuery or Dual. Calculated tables are always Import.
5. **Pick one mode for the whole report.** The default is **Import**: it was tested end to end on Reinsurance Manager.
   - Select the DirectQuery and Dual tables (Ctrl+click) → **Storage mode** → **Import**. Desktop warns the change
     can't be undone; click **OK**. It then loads the data from Oracle, which can take minutes, and the file grows a
     lot (Reinsurance Manager: 2 MB → about 90 MB).
   - If Desktop offers to set related tables to **Dual**, choose Import instead. Dual makes the model mixed again.
   - Choose all-**DirectQuery** instead only if a table is too big to import. That means changing the Import
     tables, so Desktop has to rebuild them. Ask the user before doing this: it wasn't tested here.
6. Check: the status bar now says **Storage Mode: Import** (or **DirectQuery**), not *Mixed*.
7. Click through every page and check the numbers match the original.
8. **Save** (Ctrl+S) and **close** the regular Desktop.

From here on, the `- RS.pbix` copy is the working file. Don't open it in the regular Desktop again: one save there
brings PBIR back.

## Step 4: convert the report format

One file (writes a new file with `_RS` at the end of the name):

```powershell
python pbir_to_legacy.py "C:\path\Report - RS.pbix"
```

All reports at once, into a separate folder, with an automatic "does it open in Desktop for Report Server" test:

```powershell
python pbir_to_legacy.py "C:\path\to\working_copies" --out-dir "C:\path\to\converted" --verify
```

What it prints:

```
SKIP     already_classic.pbix  (already in the classic format; no conversion needed)
OK       Report A - RS.pbix -> ...\converted\Report A - RS_RS.pbix  (3 pages, 89 visuals, 8 bookmarks, 0 drillthrough)
           Desktop: opened
```

- Input files are never modified. Existing outputs are kept unless you add `--overwrite`.
- `check:` lines name features the converter wasn't tested against (report-level filters, bookmark groups, some
  page-view settings…). Look at each one in Desktop in Step 5.
- `Desktop: refused` usually means the report is still a composite model (Step 3).
- Only convert files that have been through Step 3. Converting a mixed file works, but it still won't open.

## Step 5: open in Desktop for Report Server and check

For each converted file:

1. Open it in **Power BI Desktop for Report Server**.
2. It must open without the composite-model message. If the message appears, a table is still DirectQuery or
   Dual: go back to Step 3.
3. Go through **every page**. List each visual that shows ⊗ / *"Can't display this visual"* or is blank.
4. Check drillthrough (right-click a data point → *Drill through*), bookmarks, page-navigation buttons, hidden pages
   and custom visuals.

## Step 6: replace visuals Desktop for Report Server can't show

Desktop for Report Server is a few months behind the regular Desktop, so recent features can fail. Seen so far:

| Feature | Seen where | Replace with |
|---|---|---|
| **Measure inside a text box** (dynamic text) | Reinsurance Manager, Treaty Portfolio header: `DSS_DICTIONARY[RI P1 Page Title]`, `[RI P1 Page Desc]` | Classic **Card** with the same measure, **Category label** off, same font, size, colour and background, left-aligned |
| **New card visual** | Earlier test report | Classic **Card** |
| A font that isn't installed on PCs (e.g. `anthropic-mono, …`) | Reinsurance Manager subtitle | Segoe UI |

If a different feature fails, tell the user what the visual is and what it shows. Then suggest the closest classic
visual and let the user decide. Add each new case to the table above so the next report goes faster.

## Step 7: save and confirm the format

1. **Save** (Ctrl+S) in Desktop for Report Server.
2. Run the format check from Step 1. Every finished file must say **classic**. If one says PBIR, the preview features
   in Step 0 are still on: switch them off, restart Desktop, save again.

## Step 8: publish and set up refresh

1. In Desktop for Report Server: **File → Save as → Power BI Report Server** → enter the portal address,
   e.g. `http://<server>/reports` → choose the folder → OK.
2. Open the report in the browser and click through every page.
3. **The Report Server machine needs the Oracle client**, because it connects to Oracle itself (to refresh imported
   data, or to run every query for a DirectQuery report):
   - 64-bit Oracle client (or ODAC) installed on the server.
   - Every TNS name the reports use must resolve on the server (same `tnsnames.ora` entries as on the laptop).
     Reinsurance Manager uses **`salamakssup`**. To find another report's TNS name: Power Query (**Transform
     data**) → a table → **Advanced editor**, the text inside `Oracle.Database("…")`.
   - This is a server-admin task, done once for all reports.
4. In the portal: the report's **⋯ → Manage → Data sources** → enter the Oracle user name and password (the
   user types them) → **Test connection** → **Save**.
5. Import reports only: **Manage → Scheduled refresh → New scheduled refresh plan** → how often (e.g. daily, after the
   warehouse load) → **Create**. Run **Refresh now** once and check it succeeds. Several reports can share one plan
   schedule.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| *"This file uses a composite model…"* in Desktop for Report Server | A table is still DirectQuery or Dual | Step 3, on the regular Desktop |
| Upload fails: *"There was an error uploading your .pbix file"* | File is still PBIR | Step 4, then Step 7 |
| Save in Desktop for Report Server writes PBIR again | PBIR preview features still on | Step 0.2, restart, save again |
| *"corrupted or created by an unrecognized version"* | Old converter version, or the file was changed by hand | Re-run `pbir_to_legacy.py --overwrite` on the Step 3 file |
| Regular Desktop sits on "Working on it" | Hidden sign-in window, or Desktop is stuck | Look in the taskbar; or close Desktop and reopen the file |
| Visual shows ⊗ in Desktop for Report Server | Feature newer than this release | Step 6 |
| Report opens on the server but refresh fails | No Oracle client / TNS entry on the server, or no credentials | Step 8.3 and 8.4 |
| Save to server fails, even for a blank new report | Desktop release doesn't match the server | Reinstall Desktop for Report Server from the portal's Download menu |
| Report connects live to a Power BI service (cloud) semantic model | Report Server can't use cloud models | Rebuild the model inside the report from Oracle; ask the user first |

## Going forward

- Edit these reports **only in Power BI Desktop for Report Server**. Opening and saving one in the regular Desktop
  turns it back into PBIR (fix: Step 4 again).
- Keep every report in one storage mode. Adding one DirectQuery or Dual table to an Import report makes it a
  composite model again, and Report Server refuses it.
- Build new Report Server reports in Desktop for Report Server from the start. Then none of these steps are needed.
