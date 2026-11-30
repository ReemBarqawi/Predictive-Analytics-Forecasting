# Saved scenarios (v2 P1-17, P1-16)

A scenario is one value for each What-If slider. Picking one in the report's **Scenario** slicer sets the What-If page
(and every measure that reads the What-If inputs or `Rec Case`) to it. Nothing picked = the sliders.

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
4. The scenario is in the Scenario slicer a few seconds later in Desktop (`refresh_desktop`), else after a refresh.

Tested 2026-11-29: the form saved a typed name and note; a blank name, an off-grid price and HTML or quotes in a name
were handled; a real browser submit saved #18 and the tab closed itself. Test rows deleted.

Settings (`config.toml [scenarios]`): `service_host` (`127.0.0.1` = this computer only), `service_port` (8050),
`user_header`, `duplicate_seconds`. Per machine, `config.local.toml [scenarios] save_url` points the button at it
(this laptop: `http://localhost:8050/save`); run step 27 after changing it.

**No refresh in Desktop.** With `refresh_desktop = true` the service reloads only `dim_scenario` in the open Power BI
Desktop after each save (`tools/refresh_scenarios_desktop.ps1`): the scenario is in the slicer a few seconds later, on
the next click. Tested 2026-11-29 (#11 saved, in the open model's list without a refresh, same result as the sliders).

**DirectQuery tried and dropped (2026-11-29).** `dim_scenario` in DirectQuery on the view `dbo.vScenarios` showed the
saved scenarios live, but Power BI Report Server's edition refuses a model that mixes DirectQuery and import tables
("Combining DirectQuery and imported data isn't supported"), so every other table failed. It is back on import. The
view stays (presets in `dbo.ScenarioPresets`, step 27's checks in `dbo.ScenarioRules`): APEX can list scenarios
from it, and it is ready if a later edition allows mixed models. On the published report a new scenario appears after
the report's scheduled refresh.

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
