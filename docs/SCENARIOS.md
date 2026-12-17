# Saved scenarios (v2 P1-17, P1-16)

A scenario is one value for each What-If slider. Picking one in the report's **Scenario** slicer sets the What-If page
(and every measure that reads the What-If inputs or `Rec Case`) to it. Nothing picked = the sliders.

## Opening a saved scenario: the link design (chosen 2026-12-03)

On Report Server the Scenario slicer only shows scenarios that existed at the report's last refresh (the model is
import; Report Server cannot mix DirectQuery with import, nor refresh one table). So a scenario is opened by a
**link**, not by a row in the model:

```
What-If page "Save as scenario" ─► save page (name) ─► dbo.Scenarios ─► step 27 builds the scenario's link
                                                                         └─► dbo.ScenarioLinks
"Saved Scenarios" paginated report ◄── dbo.vScenarioList (read live every time it opens)
      └─ click a name ─► the Power BI report?filter=<each slider = its value> and <case> and <segment>
                         ─► every page uses the scenario; the sliders show its values
```

- **No refresh, no saved sign-in on the Power BI report.** Every allowed value is already in the model; the link
  only picks them.
- **The SL tables** (`SL Price`, `SL Commission`, `SL Admin`, `SL NB Growth`, `SL Frequency`, `SL Inflation`,
  `SL Case`): calculated copies of the sliders' values (and dim_case) that no slicer uses. The link filters these,
  not the slider tables: each slider keeps a saved selection (0) in the report, and a link filter on the same column
  is combined with it and matches nothing (found 2026-12-03: the page opened with no values). The six `WI ... Value`
  inputs and `Rec Case` read: the dropdown scenario, else the link's value (when an SL table is filtered), else the
  slider. `WI Link Scenario` says whether the report was opened from a link; `WI Scenario Banner` then names the values.
- **The link** (`27_scenarios.report_link`): the seven SL columns and the parts of SCOPE that were picked
  (`dim_zone_summary[ZONE]`, `dim_business_class[CLASS_DESC]`, `dim_product[POLICY_TYPE_DESC]`). Names with spaces
  are written `_x0020_`. Tested on Report Server 2026-12-03: a 10-filter link applied on every page.
- **The list:** `powerbi/paginated/Saved Scenarios.rdl` (presets first, then saved newest first; a "Saved by"
  filter). Windows sign-in of the viewer (integrated security), like Management Alerts. Publish or replace it:
  `powershell -ExecutionPolicy Bypass -File tools\publish_paginated.ps1 -Rdl "powerbi\paginated\Saved Scenarios.rdl"`
- **Settings** `[scenarios]`: `report_url` (the Power BI report the links open) and `list_url` (the list; the save
  page links to it), per machine in `config.local.toml`. Step 27 rewrites the links on every run and every save.
- **Limits:** a link sets one set of values (one segment's what-if). A plan with different values per segment is a
  separate design (open question for the manager). While opened from a link the sliders are fixed to the scenario's
  values; open the report without the link (or Reset to default) to use them freely. The report's header cannot show
  the scenario's name (it is not in the model); the list does.
- **Desktop steps:** clear the What-If page's leftover page filters (class Fire, Property All Risks, Western); add a
  "Saved scenarios" button (Web URL = `list_url`); remove the Scenario slicer from the page (it only knows scenarios
  as of the last refresh); publish.

Built 2026-11-29: the table, the presets, the pipeline step, the Power BI side and the Save link. **Still to do:** the
APEX page (below), the slicer and the Save button on the pages (Desktop), and the other pages reading the scenario
(Safe Zone P1-18, Action plan, Alerts, print pack).

## How it flows

```
config.toml [scenarios] presets ─┐
                                 ├─► step 27 (27_scenarios.py) ─► 03_dims/dim_scenario.csv ─► Power BI dim_scenario
dbo.Scenarios (results DB) ──────┘        checks every value                                    └─► Scenario slicer
      ▲
      └── APEX page (later) ◄── What-If page "Save as scenario" button (WI Save Link)
      └── command line now:  python pipeline/27_scenarios.py add --name ... --price 0.05 ...
```

## The table

`dbo.Scenarios` in the results database (`[results_db]` in `config.local.toml`; created by `settings_db.py` on first
use). Without `[results_db]` the saved scenarios are in `<data>/scenarios_saved.csv`.

| Column | Meaning |
|---|---|
| SCENARIO_ID | number, given by the database |
| SCENARIO_NAME | name shown in the slicer |
| PRICE_CHANGE, COMMISSION_CHANGE, ADMIN_CHANGE, NB_GROWTH | your decisions, as shares (0.05 = +5%) |
| FREQUENCY_TREND, CLAIMS_INFLATION, PRICE_CASE | market and claims conditions; PRICE_CASE = low / base / high |
| SCOPE | the selection it was made on (information only) |
| NOTE | free text |
| STATUS | draft / approved / retired (retired ones are hidden) |
| SAVED_BY, SAVED_AT | filled by the database |

Presets (always shown, status approved): **No change** (built in) and the `[[scenarios.presets]]` in `config.toml`
(demo defaults Conservative and Growth, decision pack D8).

## Checks (step 27)

A scenario reaches the report only if its price is on the optimizer's price grid (`fact_scenario_results`), every other
slider is inside its slider's range, and its price reaction is a known case. A failing one is left out and named in
the step's output. The ranges in `27_scenarios.py` (`SLIDER_RANGES`) match the report's slider tables: change both.

## Command line (until APEX)

```
python pipeline/27_scenarios.py add --name "Growth plan" --price 0.05 --nb-growth 0.10 --case low --note "..."
python pipeline/27_scenarios.py list
python pipeline/27_scenarios.py retire --id 3
```
Then refresh the report (the step writes `dim_scenario.csv` itself; no full pipeline run needed).

## Power BI

- Table `dim_scenario` (import from `03_dims/dim_scenario.csv`), not related to any table. Slicer field:
  `SCENARIO_LABEL` (single select, sorted presets first).
- `WI Scenario Picked`; the six `WI ... Value` input measures and `Rec Case` read the scenario when one is picked.
  `Rec Case` keeps the row's case inside a visual split by case (the stress table).
- `WI Impact HTML` puts "Scenario: name" first on its second line; its "Plan, no change" column ignores the scenario.
- `WI Scenario Banner`: one line for the page header (which scenario, or "the page uses the sliders").
- `WI Save Link` / `WI Save Label`: the Save button's web link and text. Blank link and "not connected yet" until
  `[scenarios] save_url` is set.
- Checked on Oracle: Conservative and Growth give exactly the result of the same values set on the sliders
  (−32.49M and −59.00M); the bridge still adds up.

### On the pages (Desktop, by hand)

1. What-If: a Scenario slicer (`dim_scenario[SCENARIO_LABEL]`, dropdown, single select) at the top of the left column,
   a card with `WI Scenario Banner` under the title.
2. A button "Save as scenario": Action = Web URL, URL fx = `WI Save Link`, text fx = `WI Save Label`.
3. Sync the Scenario slicer to the pricing pages (View > Sync slicers) once those pages read it.

### Safe Zone reads the picked plan (P1-18, built 2026-12-06)

- **The map's cells** (`SZ Premium`, `SZ Claims`, `SZ Expenses`, `SZ Retention`, `SZ Retained Policies`,
  `SZ Fails Retention`, `SZ Break-even Price Change`, `SZ Target Price Change`, `SZ Opt Profit`,
  `SZ Opt Combined Ratio`): with a plan picked they add the segments up one by one (hidden helpers in
  `05 Safe Zone\Segment`), each at the plan's own price reaction, commission and admin change; the cell still sets the
  price and the claims cost change. Before, a plan whose values differ by segment gave a blank value, which the map
  read as 0 (commission and admin) or "base" (price reaction). With no plan picked, nothing changes.
- **The plan's point** (`05 Safe Zone\Plan`): `SZ Plan Price Change` (premium-weighted average when it differs by
  segment, `SZ Plan Price Varies`), `SZ Plan Claims Change`, `SZ Plan Combined Ratio`, `SZ Plan Profit`,
  `SZ Plan Retention` (What-If page figures, new-business growth included), `SZ Plan Name`, `SZ Plan Show`. On the
  map they are filled only in the 0% / 0% cell (`SZ Plan Anchor`), so they run once, not for every cell.
- **Map** (`powerbi/deneb/safe_zone_map.vega.json`): a purple diamond at the plan's price and claims change (between
  columns and rows when it falls between steps), with its name, a tooltip (result, customers kept, difference to
  the optimum), a subtitle note and a "Picked plan" legend entry, all only while a plan is picked.
- **Checked by DAX (2026-12-06):** no plan: every cell, break-even (+6.00%), target (+12.00%) and optimum (24.58M)
  identical to before; Conservative (+10%, high case): same as setting the high case without a plan, and its point
  equals the map cell +10% / +5% to the riyal (−4,083,474); TEST plan A (mixed cases): premium equals a hand sum per
  segment. Commission and admin could not be checked with figures: the current run has none (`after_commission`,
  `include_admin = false`).
- **Speed:** with a plan the map takes about 4.7 s from a cold cache (no plan: under 0.1 s), the same work as the
  What-If page.
- **Exact values, not the nearest 5% (2026-12-06):** the map keeps its 5% grid and inserts exact lines only when
  needed. Optimal column at the exact optimum (★ +22.00%, `SZ Opt Combined Ratio` / `SZ Opt Profit`); What-If column
  at the exact What-If price (◆ +16%) and row at the exact claims change (◆ −3.96%) (first version; replaced below by marker rows)
  (`05 Safe Zone\Choice`: `SZ Choice Col / Row / Combined Ratio / Profit`, computed once per column or row through
  `SZ Anchor Col` / `SZ Anchor Row`); the cell where the optimal column meets the What-If row is filled from the
  optimal column's own straight line. The What-If choice is the picked plan, else the sliders as they are
  (`SZ Plan Name` = "What-If choice"); nothing is inserted at 0% / 0% with no plan. The map's cells leave out the
  new-business growth slider (its basis is the renewal book); the subtitle gives the What-If page figure.
  Checked: +16% / −3% gives 88.55% in the exact cell, the same as the What-If page; inserted row = 0% row × 0.97.
  Style (user, 2026-12-06): no dashed lines and no star or diamond. The optimum's cell (its price, 0% claims) has a
  green border and a green column header; the What-If cell a red border and red headers on its column and row; the
  legend shows a green and a red bordered square.
- **Every cell selectable (user, 2026-12-06):** the exact cells are now real rows, so they cross-filter the page
  like any other cell. `SZ Price Change` has two marker rows (10 = optimal price, 11 = What-If choice) and
  `SZ Claims Change` one (11 = What-If choice); they are labels, not prices. `SZ Price Value` / `SZ Claims Value`
  turn them into the real value: optimal = `SZ Opt Price Value` (each segment at its own optimum, the money measures
  then add segments one by one through `SZ By Segment`); What-If = `SZ Choice Price Avg` / `SZ Choice Claims Avg`
  (the plan per segment, else the sliders). The map places a marker at its exact value and drops it when that value
  is already a 5% step. The card, break-even bar and policies count follow the clicked exact cell.
  Checked by DAX: no plan, What-If +16% / −4%: marker cells equal the old `SZ Choice` / `SZ Opt` figures; plan
  Conservative: marker column, row and cell equal `SZ Choice Col / Row / Combined Ratio` and `SZ Opt Combined Ratio`
  to the last digit. `SZ Choice *`, `SZ Opt Combined Ratio` and `SZ Opt Profit` are no longer read by the map and can
  leave its Values well. Backup before the change: `data/real/backups/sz_exact_cells_2026-12-06`.
  Two traps found in testing: (1) the map must not overwrite `Price change` / `Claims change` on its rows (Vega kept
  stale copies: marker columns showed at +1000% / +1100% and one cell was wrong); the placed values live in `px` /
  `py`. (2) A map click reaches the card as one filter on the (claims, price) pair; with that combined filter the
  engine takes the wrong branch of any IF that tests the price value (even `IF ( v > 0.3 )` with v = 10), so marker
  cells came out blank. `Safe Zone Card HTML` turns the pair into two separate column filters (TREATAS of VALUES)
  before calling the body. Any new visual that follows the map's selection needs the same wrapper.
  Checked in Desktop: optimal +22% / 0% → card 107.93% (= map, = subtitle); +22% / +23% → 132.75%; What-If
  +5% / +23% → 154.14%; normal +10% / +15% → 137.59%.
- **Field list after outside model edits:** measures added from outside (XMLA) only appear in Desktop's Data pane
  after a save (Ctrl+S); until then they cannot be added to a visual.
- **Desktop steps:** paste the spec into the Safe Zone map's Deneb editor and add the seven `SZ Plan ...` fields
  (Name, Price Change, Price Varies, Claims Change, Combined Ratio, Profit, Retention) to its Values well; sync the
  Scenario slicer to the Safe Zone page; save.

### Optimal Price card shows the picked scenario (built 2026-12-09)

- `Rec KPI Card HTML`: with a scenario picked, two columns are added, **Scenario** and **Scenario vs Recommended**,
  plus a SCENARIO box under the recommended price (its price change, premium-weighted when it varies by segment;
  the target verdict; underwriting profit against Recommended). With no scenario picked the card is as before.
- The scenario's figures are the What-If page's own measures (`WI Scn Premium / Claims / Expenses / Renewal Premium /
  Book Policies`); the renewal rate is retained / original exposure at each segment's scenario price. Both
  Recommended and Scenario use the scenario's customer reaction (`Rec Case`), labelled "(from the scenario)".
- Checked by DAX: no scenario, the card's text equals the old card's (apart from the added style rules) on the
  total, one zone and one segment; No change scenario = the "If we do nothing" column to the riyal; Conservative,
  Growth and TEST plan A equal the What-If page's premium, profit, combined ratio and policies. Fits 580 x 775 (text
  scale 1.05 while the scenario columns show, 1.2 otherwise).
- Backup and patch: `data/real/backups/scenario_card_2026-12-09` (`Rec KPI Card HTML.dax` = before).
- Desktop: the Scenario slicer must be on the Optimal Price page (Sync slicers: Sync + Visible), single select.

## Save service (stand-in for APEX, built 2026-11-29)

Power BI cannot write into its own tables (they are read-only copies; Power Apps / Power Automate write-back needs
the Power BI cloud service, not Report Server). So the Save button opens a link, and a small web service writes the
row: `pipeline/save_service.py`.

```
powershell -ExecutionPolicy Bypass -File tools\start_save_service.ps1
```

1. The What-If page's button (a normal Power BI button, not Deneb: a custom visual cannot send data, only open a
   link) opens `WI Save Link`: `[scenarios] save_url` + the slider values, the selection and a default name
   ("What-if 2026-11-29 10:10").
2. The service checks the values first (a bad link is refused before anything is typed), then shows a form: **Name**
   (the default already typed and selected), **Note** (optional), **Save** / Cancel, and the values being saved.
   Nothing is saved by opening the link.
3. Save: checked again with step 27's rules (`27_scenarios.save`; a blank name is refused), the same values saved
   again by the same user within `duplicate_seconds` are ignored (a double click), the row goes to `dbo.Scenarios`
   as draft, `dim_scenario.csv` is rewritten, and the page says "Scenario #N saved" and closes itself. The name
   becomes the slicer label: "Growth plan (#15, draft)". The APEX page later works the same way.
4. The scenario is in the Scenario slicer a few seconds later in Desktop (`refresh_desktop`), on Report Server after the refresh the service starts (`refresh_report_server`, below), else after a refresh.

Tested 2026-11-29: the form saved a typed name and note; a blank name, an off-grid price and HTML or quotes in a name
were handled; a real browser submit saved #18 and the tab closed itself. Test rows deleted.

Settings (`config.toml [scenarios]`): `service_host` (`127.0.0.1` = this computer only), `service_port` (8050),
`user_header`, `duplicate_seconds`. Per machine, `config.local.toml [scenarios] save_url` points the button at it
(this laptop: `http://localhost:8050/save`); run step 27 after changing it.

**No refresh in Desktop.** With `refresh_desktop = true` the service reloads only `dim_scenario` in the open Power BI
Desktop after each save (`tools/refresh_scenarios_desktop.ps1`): the scenario is in the slicer a few seconds later, on
the next click. Tested 2026-11-29 (#11 saved, in the open model's list without a refresh, same result as the sliders).

**Refresh on Report Server after a save (built 2026-12-02, replaced 2026-12-03 by the link design above; kept, off).**
It needs a saved sign-in on every data source of the report (28 CSV files; the API does not keep passwords on this
Report Server, so it is typed in the portal) and waits for a full refresh. Report Server cannot reload one table, so with
`refresh_report_server = true` the service runs the published report's refresh plan right after each save
(`tools/refresh_scenarios_server.ps1`, Report Server REST API, Windows sign-in of the account running the service).
The save page stays open, says "Updating the report…" and then "Ready. Press F5 on the report" (it asks the service's
`/refresh-status`). The whole model is refreshed, so it takes a while; saves made during a refresh are covered by one
more refresh, not one each. If the refresh fails, the page says so: the scenario is saved and shows after the next
scheduled refresh.

Per machine in `config.local.toml [scenarios]`: `refresh_report_server = true`, `report_portal_url` (the web portal,
on this laptop `http://jo03mw704.optimiza.ads/AmanReports`; the REST API is not under the `AmanReportServer` address)
and `report_path` (`/clean model`). Once, and again after a password change or when a republished report asks for
a sign-in again:

```
powershell -ExecutionPolicy Bypass -File tools\setup_report_server_refresh.ps1
```

It asks for the Windows sign-in Report Server uses to read the report's data files (a Windows prompt; the password
goes straight to Report Server) and saves it on every data source, then creates a daily refresh plan if there is
none. Test: `powershell -ExecutionPolicy Bypass -File tools\refresh_scenarios_server.ps1` (last line `ok: ...`).
The account needs Content Manager on the report's folder; the data sources must be files or databases the Report
Server machine can read (on this laptop Report Server runs on the same machine, so the CSVs under the project are
fine; a client server needs a shared folder or the database).

**DirectQuery tried and dropped (2026-11-29).** `dim_scenario` in DirectQuery on the view `dbo.vScenarios` showed the
saved scenarios live, but Power BI Report Server's edition refuses a model that mixes DirectQuery and import tables
("Combining DirectQuery and imported data isn't supported"), so every other table failed. It is back on import. The
view stays (presets in `dbo.ScenarioPresets`, step 27's checks in `dbo.ScenarioRules`): APEX can list scenarios
from it, and it is ready if a later edition allows mixed models. On the published report a new scenario appears after
the refresh the save service starts (above), else after the scheduled refresh.

**Who saved:** the Windows account running the service. For several users on a server: run it behind IIS with
Windows sign-in, which passes the signed-in user in a header; set `user_header` to that header's name and
`service_host = "0.0.0.0"` only then (an IT decision: machine, port, firewall).

Tested on Oracle 2026-11-29: a link built by Power BI saved #4, the scenario appeared in the slicer after a refresh
and gave the same result as the same values on the sliders; double click, off-grid price, out-of-range and
non-number values, unknown price reaction and HTML in the name were all handled. Test rows deleted.

## When APEX is available (P1-16)

1. **Table.** Create `SCENARIOS` in the product's Oracle schema with the columns above (`SCENARIO_ID` as an identity
   column, `SAVED_BY` default `SYS_CONTEXT('APEX$SESSION','APP_USER')`, `SAVED_AT` default `SYSTIMESTAMP`, the
   `STATUS` check). Point `settings_db.py` at it (or keep SQL Server and give APEX a link to it).
2. **Save page, no form.** An APEX page (or an ORDS handler) with items `P_PRICE, P_COMM, P_ADMIN, P_NB, P_FREQ,
   P_INFL, P_CASE, P_SCOPE, P_NAME`, filled from the link. A *Before Header* PL/SQL process:
   - checks each value against the same ranges as step 27 and the case against low / base / high (reject = message);
   - ignores a second identical save by the same user within 10 seconds (a double click);
   - inserts the row with `STATUS = 'draft'`;
   - shows "Scenario saved" and closes the tab (`window.close()`; where the browser refuses, "you can close this tab").
   Authentication: the APEX login (single sign-on), so `SAVED_BY` is the real user.
3. **Link.** Set `[scenarios] save_url` in `config.toml` to that page's address and run step 27: the button becomes
   live. The link sends only slider values and the selection, no customer data.
4. **See it at once.** Switch `dim_scenario` to DirectQuery on a view that unions the presets and the saved rows (or
   keep import and refresh). A list page in APEX lets the user rename, approve or retire scenarios.

## Open

- Model recommendation as a scenario needs a price per segment (the optimizer's), not one value: phase 2.
- Who may approve a scenario, and should Alerts and the print pack read only approved ones? (manager)
