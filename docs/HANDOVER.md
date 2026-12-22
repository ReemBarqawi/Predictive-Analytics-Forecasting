# Project Handover: DSS prediction (insurance pricing and forecasting DSS)

> Read this first before touching any file. Last rewritten: **2026-12-21**.
> Owner: Reem Barqawi, the only developer and data scientist on the project. There is no separate IT team:
> the owner makes the server, database and mail decisions.
> The October version of this file (synthetic data, three motor lines, Path to Profitability) is in git history.
> `docs/HANDOVER_2026-11-17.md` is a session note from November, kept for history only.

---

## 1. What the product is

A decision support system for an insurer's pricing and planning. It answers four questions for each line and segment:

1. **Where will this year and next year land?** Forecast of premium, claims and ratios, with a P10–P90 range.
2. **Which segments lose money, and why?** Profitability, claims drivers, alerts.
3. **What price change does each segment need?** Optimal Price, What-If scenarios and the Safe Zone map.
4. **What does the whole book look like with my picks?** Portfolio Plan: Keep, Optimal or What-If for each segment,
   saved as a draft and then submitted versions.

**Names:** the report and product file are now called **DSS prediction** (2026-12-06). Earlier names were
"Aman Prediction" and, in the manager's plan, "PredictDSS". The repo and some docs still use the older names.

**It is meant to be sold to many insurers, as one version for all of them.** Each company connects its own
warehouse and enters its own settings in Oracle APEX. Power BI reads only what APEX and the results database expose,
never policy-level data. This is the reason for the first rule in §8: nothing is hard-coded.

**Users:** two roles only, the executive (CEO) and the repricing manager or technical staff. Row-level security
is not built.

---

## 2. Where things stand (2026-12-21)

- **Real data only.** The pipeline runs on the company Oracle extract (`--source oracle`, the default). The synthetic
  data and step 01 are still in the repo but no longer run or checked.
- **Data ends on 2025-01-20, and that is expected.** The warehouse is a backup copy, not a live system. 2024 is the
  "current year" and 2025 the forecast year. Both are worked out from the data and never typed.
  `[report] as_of_date = 2024-12-31` keeps the pages on full-year 2024.
- **Lines:** motor (its classes come from the data) plus FGA, Marine and Medical. Medical has policies but no claims
  in the source: it loads and shows blanks, and nothing may error.
- **Full run:** about 110 minutes. It builds both result bases (§4) and ends with the reconcile gate, step 13.
  The gate had **178 checks, all passing**, on the 2026-12-21 run.
- **Report:** published on Power BI Report Server on the owner's laptop and refreshed on the server (about 76 s).
  Path to Profitability and the profitability levers were **removed on 20–21 Dec**: the product ends at Portfolio Plan.
- **Manager review:** the manager answered all 41 decision points on 2026-12-21. See §9 and
  `docs/MANAGER_ANSWERS_2026-12-21.md`.
- **Not committed:** a lot of work is sitting uncommitted (`git status`): Power BI cards (`powerbi/cards/`,
  `optimal/`, `safezone/`, `whatif/`, `outlook/`), Deneb specs, the manager answers and decision page, and pricing
  GLM edits. Commit it in logical pieces. Another session may be editing pipeline files at the same time, so stage
  only your own hunks.

---

## 3. Architecture

```
Oracle warehouse (DTWCDE, CARCDE, ...)        DSSCDE.DSS_CONFIG (company settings; APEX later)
        │ step 00 extract → data/raw/*.parquet        │
        ▼                                              ▼
Python pipeline (run_all.py) ── reconcile gate (step 13) ── results in data/real/ (CSV, both bases)
        │                                              │
        │ step 18                                      │ one Folder source (DataFolder parameter)
        ▼                                              ▼
SQL Server results DB (alerts, scenarios,      Power BI model "DSS prediction" on Report Server
plans, run log)  ◄── save service ◄────────── buttons in the report (What-If save, Portfolio Plan save)
        │
        └─ paginated reports: Management Alerts.rdl, Saved Scenarios.rdl; step 16 alerts email
```

| Piece | Where | Notes |
|---|---|---|
| Pipeline | `pipeline/`, `run_all.py`, `config.toml` (+ `config.local.toml` for secrets and paths) | Python in `.venv`; run through `run_all.py`, not step by step (see §11) |
| Company settings | `DSSCDE.DSS_CONFIG` (9 rows, `sql/config/dss_config_load.sql`), read by step 00 | Business thresholds only (§8). Per-line rows (`CF_LOB`) are not applied yet: DTWCDE needs `GRANT SELECT` |
| Results | `data/real/bases/loss/`, `data/real/bases/combined/`; the live folder `data/real/02_facts`, `03_dims` holds hard links | `switch_basis.py` flips the live basis; `docs/RESULT_BASES.md` |
| Results DB | SQL Server 2025 Developer, default instance on JO03MW704 | Step 18 loads it. `pipeline/settings_db.py` defines the tables (Scenarios, PortfolioPlan, PortfolioPlanPick, AlertRecipients, run log) |
| Save service | `pipeline/save_service.py`, started by `tools/start_save_service.ps1` | Restart it after any pipeline code change: it keeps old modules loaded |
| Report Server | portal `http://jo03mw704.optimiza.ads/AmanReports`, report `/clean model`, REST API under `/AmanReports/api/v2.0` | ReportServer DB on the Developer instance (has SQL Agent, needed for refresh plans) |
| Power BI file | `C:\Users\rbarqawi\Desktop\DSS prediction.pbix` (copy of the server's `/clean model`) | The `predicting_insurance_DSS4*.pbix` files in the repo are **old**: don't use them. `powerbi/model/` (TMDL) and `powerbi/report/layout.json` are exports; layout.json dates from 12-17 and still shows the removed PTP page |
| Deployment plan | `docs/DEPLOYMENT.md` | Option A (Python + scheduled task) now; Option B (packaged engine) for production |

---

## 4. Data and the main business rules

**Sources** (`sql/`, step 00):
- Policies: `V_UW_DATA` only. **No reinsurance fields or views ever** (`VW_REI_*`, bordereaux).
- Claims: `V_CLM_DATA`, payments `V_PAY_DATA`, reserve history `CARCDE.CAR_RESTMT_OS_DET`. The DTW monthly claim
  tables are empty.
- Vehicles and the renewal link: `CARCDE.VCAR_MAX_VEHICLE_ENDT` (chassis number).
- Any schema may be used for now. Code that depends on non-DTWCDE tables is noted in case the "DTWCDE only" rule
  comes back.

**Rules every page follows:**

| Rule | Value today | Source |
|---|---|---|
| Year basis | Written year: policies written in the year, whole premium (2024 = 358.9M). Alerts are the exception and use in-year premium | `[report] year_basis`; the "needs finance approval" flag is shown |
| Claims | **Total = Paid + Outstanding + IBNR − Recovery** on every page, net of recovery received so far (since 2026-12-08). The forecast still trains on gross history | Manager's formula. IBNR comes from step 14 reserving |
| Expenses | **All in or all out.** Default: without commission and without general expenses (the `loss` basis) | `INCLUDE_COMMISSION`, `INCLUDE_GENERAL_EXPENSES` in DSS_CONFIG; both bases are always built |
| Claims rates | Always on full premium, on both bases (`pipeline/basis_premium.py`): ultimate and forecast claims are identical on both | |
| Large claims | One logic everywhere (`pipeline/large_claims.py`): rolling spread with a credibility blend | |
| Renewal | Same policy = renewal; a new car = new business. Measured with the chassis link (step 17), window −30/+60 days (a company setting) | Known gaps: sold cars, fleets. Asked the DBA for a previous-policy-number field |
| Target | One target combined ratio (95%) from settings → `dim_report_window[TARGET_COMBINED_RATIO]` → `[Target Combined Ratio Value]`. No slider | A target per line is the next build (A1) |
| Formatting | Percents, points and M/K/B amounts always show two decimals | |
| Classes | Never hidden or named in code. A class without results shows "No forecast for …" | |

Open data questions for the DBA: FGA policy year 2024 is about 75% missing from `V_UW_DATA`, so it is left out as
"possibly incomplete". Fire has 2026 rows with impossible premiums. Marine Open Cover policies carry a 1–2 SAR nominal
premium. 4,359 motor claims recovered more than their amount (the recovery is capped at the claim).

---

## 5. Pipeline (run order in `run_all.py`)

`python run_all.py --source oracle` runs everything. `--from N` and `--only N M` run part of it; the gate (13)
always closes a run. A failed gate means: do not refresh the report.

| Order | Step | What it does |
|---|---|---|
| 1 | 00 `extract_oracle` | SQL → `data/raw/*.parquet`, including DSS_CONFIG |
| 2 | 23 `validate_extract` | Checks the extract and reports per-line settings rows |
| 3 | 01 `prepare_real` | Builds fact_policy, fact_claim, exposure and segments |
| 4 | 20 `lines_quality` | Quality rules for the other lines (detect, flag, exclude with a reason) |
| 5 | 04 `backtest` | Rolling-origin test (6 cut-offs). Picks the GLM training window and **each book's pricing method** (GLM or flat, `fact_book_method.csv`); scores LightGBM as a challenger |
| 6 | 02 `glm_refit` | Motor frequency and severity GLMs (Tweedie power from the data, precision-weighted shrinkage) |
| 7 | 03 `pure_premium` | Per-policy expected claims and adequacy |
| 8 | 14 `reserving` | Claims to ultimate, IBNR (Bornhuetter-Ferguson / Cape Cod) |
| 9 | 17 `renewal` | Renewal rate per segment (chassis link) |
| 10 | 11 `build_alerts` | Alert basis (current and future flags) |
| 11 | 05 `segment_performance_by_year` | Yearly segment results (Power BI's `fact_segment_performance`) |
| 12 | 07 `forecast_seasonal` | Seasonal forecast, P10–P90, year outlook (mid-year as-of ready, `docs/MIDYEAR_AS_OF.md`) |
| 13 | 08 `forecast_kpi_cards` | KPI cards, time series, `dim_metric` |
| 14 | 21, 22, 24, 25 | Other lines: credibility loss-ratio price indication, forecast, pricing book in motor's layout, alert inputs |
| 15 | 09 `profit_optimizer` | Price per segment for every book (§6) |
| 16 | 10 `underwriting_pnl` | Underwriting P&L and bridge |
| 17 | 27 `scenarios` | What-If presets and saved plans, checked on step 09's grid; Portfolio Plan tables |
| 18 | 12 `report_window` | `dim_report_window` (years, target, flags) and the small report copies Power BI loads |
| 19 | 15 `official_alerts` | Management alerts at the target |
| 20 | 26, 19 | Reports only: claim calendar patterns; data breaks and training windows |
| gate | 13 `reconcile` | 178 checks |
| after | 18 `load_results_db`, 16 `email_alerts` | Only when both bases pass |

Removed in December: step 06 (levers), step 28 (PTP actions) and step 11's portfolio alerts (`fact_alerts.csv`).
Tests are in `tests/` (unit tests plus `test_pipeline_scenarios.py` and `make_company.py`, which builds a fake second
company to prove nothing is company-specific).

---

## 6. Methods in one page

- **Expected claims per segment:** the segment's own reserved experience × a bias-corrected claims trend, with
  credibility measured from the data. The GLM only shares claims *inside* a segment: its totals were less accurate at
  segment level.
- **Pricing model per book:** step 04 tests each book. On the 12-21 run Motor uses the GLM (strength 0.6). FGA is
  priced flat with a warning, because its GLM does not converge. Marine uses the GLM, which the Open Cover premiums may
  inflate. Risk ranking is weak: **Gini ≈ 0.16**, because the data lacks vehicle value, no-claims level and driver
  details. A test with today's charged premium as a factor reached a Gini of 0.26 (on a copy:
  `data/real/backups/price_model_2026-11-26/`). Our reply to the manager (A11) is not to use it while prices are per
  segment: it changes only 2 of 66 motor decisions, and it would learn from its own prices.
- **Price rule:** the **smallest increase that reaches the target** within the retention floors (segment 89% and
  portfolio 94% of renewers, `floor_basis = "relative"`). Price limits come from the data (−39% to +41% on the 12-14
  run). A price cut is allowed only when a segment is more than 2 standard errors under target; none qualifies today.
  Thin segments borrow from their class through credibility, not a typed count.
- **Customer price reaction:** **the company has no quote data**, so this is an assumption shown as low / base / high:
  2.96 / 4.90 / 7.73% of renewers lost when the price rises 10% (DSS_CONFIG). New business reacts the same way
  (`nb_price_reaction = 1.0`). The reaction can't be estimated from renewal data, because market cycles swamp it.
- **Forecast:** seasonal model with P10–P90 ranges, claims development from the reserve history, and holiday effects
  tested (kept on motor by the owner's choice; to test on the other lines, C5).
- **Alerts:** two flags, current and future, with TITLE / ISSUE / IMPACT / ACTION text. They feed the Management
  Alerts paginated report and the email, which goes only to the owner while testing.

Details: `docs/PRICING_METHOD_TEST.md`, `docs/ITEM4_PRICING_GLM.md`, `docs/CREDIBILITY.md`, `docs/ALERTS_METHOD.md`,
`docs/RETENTION_RENEWALS_NEW_BUSINESS.md`, `docs/MIDYEAR_AS_OF.md`.

---

## 7. Report pages

| Page | What it shows |
|---|---|
| Outlook | Three cards: Now, Forecast, Do better |
| Forecast | Premium, claims and ratios with the P10–P90 range. Renewal / new business split appears only in the premium tooltip |
| Profitability (+ hidden sub-pages: Claims drivers, model result) | Expected result by segment, the expected result matrix (Deneb), claims drivers (more claims or dearer claims) |
| Optimal Price | The recommended change per segment, its binding constraint, and the low/base/high cases |
| What-If Pricing | Sliders per segment (price, market, claims, expenses). Plans saved through the save service, opened through the "Saved Scenarios" paginated report with `?filter=` links |
| Safe Zone | Map of the price × claims space with the optimum (★) and the What-If choice (◆) |
| Portfolio Plan | Decomposition-tree picker; Keep / Optimal / What-If per segment (default: Keep). One company draft, Submit creates v1, v2…; the latest submitted plan counts |

Shared card design: every HTML card uses the hidden measure `[Card CSS]` (one text size, no scrolling).
Check the fit with `powerbi/cards/render_cards.ps1` and apply with `apply.ps1`.

To check in the file: whether the hidden lever pages (Risk-Based, Bonus-Malus, uw) are still there after the
PTP clean-up. If they are, they should go.

---

## 8. Product rules (don't break these)

1. **No hard-coded assumptions** (`docs/PRODUCT_RULES.md`). Every number is (1) derived from the company's data,
   (2) a company setting with a data-derived default, or (3) a documented method constant. No typed years or dates,
   ever: derive them from the valuation date.
2. **DSS_CONFIG holds business thresholds only.** A value goes there only if it is a threshold, the business must
   control it, *and* the data can't decide it. Rules the data can decide (credibility, cut-offs, limits) are never
   settings.
3. **General rules before results.** Handle bad data by detecting, flagging, excluding with a reason and reporting.
   Never patch one dataset to make the results look good.
4. **One version for every company.** The only per-client parts are the data mapping and the settings values.
   Product tables live in their own schema, never in the warehouse.
5. **Settings per department belong in APEX:** target, general expense %, price reaction, gender and nationality
   toggles, alert recipients. Until APEX exists they come from DSS_CONFIG or `config.toml`.
6. **Keep the original until a change is proven.** Try method changes on a copy (`data/real/backups/...` or
   `tests/pipeline_copy/`) and port them only through the gate, with the owner's OK.
7. Show assumptions as ranges (low/base/high), never as measured values.
8. Keep "needs manager review" flags in the repo; never show them on report pages, except the two existing
   on-screen flags (year basis, method review).

---

## 9. Decisions

The manager answered on **2026-12-21**. The full record with our replies is in `docs/MANAGER_ANSWERS_2026-12-21.md`,
and her answers are on the manager decisions page (artifact `50161e46-d53e-4b84-8b00-700441e698f7`).

| Status | Points |
|---|---|
| **Decided** | A4b, A4c (one renewal and one book figure on every page), B4 (cut-off and maturity as built), B5 (without commission and admin by default; APEX switch), B6 (the low-premium motor policies are normal motor), C2 (forecast range), C3 (no premium-needed line), C8 (the Oracle extract only builds the product), D1 (gross), D6 (What-If option B), E2 (motor classes) |
| **To build** | A1 target per line · A2 price reaction in APEX, base leads · A6 general expenses per line · A7 gender and nationality as APEX toggles (off) · A12 credibility replaces the last count cut-off · C5 test holidays on the other lines · D4 What-If bridge starts from the actual result (current year) or expected claims (plan) · D5 Medical through the structure once its claims arrive · D8 presets = No change + custom only · E1 alerts email in APEX |
| **Reply sent, waiting for her** | A3 floors from the company's own history · A5 keep the price rule · A8 keep one price per segment · A9 auto-pick GLM vs LightGBM, with an "explainable only" setting · A11 don't use today's premium as a rating factor · B1 keep the written year · B2 BF, then chain-ladder from an age the data chooses · C1 dashed "Estimate" part · C7 three-part validation · D2 portfolio target = premium-weighted line targets · D7 large-claim row and chain-ladder column |
| **Open** (demo default stays) | A4 renewal window, A13, B3, B7 (rating inputs: vehicle value, no-claims level, driver) |
| **Closed** | A10, D3 (Path to Profitability and levers removed) |
| **To confirm again** | X1, X2 were cleared on the page on 21 Dec; she needs to click Agree again (the product is unchanged) |

Owner decisions that stand (don't re-open them):
- No Path to Profitability page and no levers (20–21 Dec). `WI Lever`, the What-If slider picker, is a different
  thing and stays.
- No renewal / new-business slicer; the split shows only in tooltips and card rows.
- No target slider. No quote-log request (the company has none).
- Marine stays on the GLM split while the Open Cover question is open.
- Pre-computed Python scenarios and a results DB, not Power Apps (licensing).
- Power BI pages are not split into two dashboards; the roles share one report.

---

## 10. What's next

**Build (manager direction):** A1, A2, A6, A7, E1 together: a per-department settings table that the pipeline reads
(DSS_CONFIG `CF_LOB` rows first, APEX later). Then A12, D4, D8, C5, D5.

**Waiting on others:**
- The manager's replies (A3, A5, A8, A9, B1, B2, C1, C7, D2, D7, X1, X2). A3 is about a day's build once she agrees.
- The DBA questions in §4, the `GRANT SELECT` on DSSCDE for DTWCDE, and a previous-policy-number field.
- Finance approval of the written-year basis.

**Housekeeping:**
- Commit the uncommitted work in pieces (§2).
- Remove the old `predicting_insurance_DSS4*.pbix` files from the repo root.
- Export the current model TMDL and layout from `DSS prediction.pbix` into `powerbi/`.
- Delete leftover test scenario plans (e.g. "TEST plan A", #38) if they are still in `dbo.Scenarios`, then rerun step 27.

**Later:** print pack (one pack following the page logic), a month-by-month "when you will see it" chart from
Portfolio Plan, per-policy prices once B7's rating inputs exist, and a profit-maximizing price rule once quote data
exists.

Live lists: **plan tracker** (artifact `9d4bda27-b065-4781-ad88-31d11b4c816f`, db `items`, `done == false` = open)
and `docs/IMPROVEMENT_PLAN_V2.md`.

---

## 11. Working notes and traps

- **Run steps through `run_all.py`.** A step run by hand without `AMAN_BASIS` writes into the live hard links in place.
  Python: `.venv/Scripts/python.exe`, with `PYTHONIOENCODING=utf-8`.
- **Power BI Desktop for Report Server only**, with the PBIR preview off (`docs/PBIRS_REPORT_FORMAT_GUIDE.md`).
  When Desktop opens a report from the server, Ctrl+S uploads to the server, not to a local file.
- **Never change M queries, parameters or storage mode through XMLA / the modeling MCP:** it desyncs Desktop's Power
  Query copy. Measures, columns and calculated tables are safe to change that way. Report Server can't mix
  DirectQuery and import.
- XMLA-added measures appear in Desktop's Data pane only after Ctrl+S.
- **The fx field picker's "All data" list is empty** in Desktop RS (Sept 2026 build). Put the measure in the Tooltips
  well and pick it under "Data in this visual". For buttons, edit the layout JSON (with Desktop closed and a backup).
- Deneb looks empty in the in-app browser (sandbox). Check visuals in a normal browser.
- The REST API does not keep data-source passwords on this server; set them in the portal.
- Speed: almost every visual sits at the ~330 ms cold-query floor. Cut visuals before rewriting DAX
  (timing scripts: `data/real/backups/dax_perf_2026-12-06/`).
- Backups before risky changes go in `data/real/backups/<topic>_<date>/`.

---

## 12. Document map

| Topic | File |
|---|---|
| Product rules and settings inventory | `PRODUCT_RULES.md` |
| Data workflow and run checks | `DATA_WORKFLOW.md`, `DATA_CUTOFF.md`, `NON_WAREHOUSE_SOURCES.md` |
| Result bases | `RESULT_BASES.md` |
| Pricing | `PRICING_METHOD_TEST.md`, `ITEM4_PRICING_GLM.md`, `CREDIBILITY.md`, `TARGET_CR.md` |
| Claims and recoveries | `RECOVERIES_PLAN.md`, `METRIC_STANDARD.md`, `RATIO_LABELS.md` |
| Renewal | `RETENTION_RENEWALS_NEW_BUSINESS.md` |
| Scenarios and Portfolio Plan | `SCENARIOS.md`, `WHAT_IF_REPLAY.md`, `PATH_TO_PROFITABILITY.md` (history + §7c plan saving) |
| Page reconciliation | `PAGE_RECONCILIATION.md` |
| Other lines | `OTHER_LINES_CHECKS.md` |
| Manager | `MANAGER_DECISION_PACK.md`, `MANAGER_ANSWERS_2026-12-21.md` |
| Deployment and Report Server | `DEPLOYMENT.md`, `PBIRS_REPORT_FORMAT_GUIDE.md` |
| Plans | `IMPROVEMENT_PLAN_V2.md` (current), `MODEL_IMPROVEMENT_PLAN.md`, `TASK_PLAN.md` (older decisions table) |
| Old audit | `REPO_AUDIT.md` (October, historical) |

---

## 13. Terms

| Term | Meaning |
|---|---|
| Book | A line priced on its own: Motor, or each other-lines department |
| Segment | Zone × class × policy type (86 priced segments on the 12-21 run) |
| Loss ratio / combined ratio | Claims ÷ premium after commission / (claims + commission + general expenses) ÷ full premium. Which one shows depends on the basis |
| Total Claims Amount | Paid + Outstanding + IBNR − Recovery |
| Written year | A year's figures count only policies written in it, with their whole premium |
| Technical price | Expected claims loaded for expenses and the target margin |
| Retention floor | The share of would-be renewers a price must keep (segment 89%, portfolio 94%) |
| Sensitivity case | Low / base / high customer reaction to price (an assumption) |
| Binding constraint | Why the optimizer stopped: target reached, floor, price limit |
| Keep / Optimal / What-If | The three choices per segment in Portfolio Plan |
| Draft / submitted plan | One company-wide draft; Submit creates numbered versions; the latest submitted version counts |
| Gate | Step 13's reconcile checks; a failure blocks the refresh |
