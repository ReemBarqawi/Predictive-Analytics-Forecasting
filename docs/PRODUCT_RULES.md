# Product rule: no hard-coded assumptions

> **Status: agreed 2026-10-22, mostly built. Inventory re-scanned 2026-12-13 (§4).** Most values from
> the first scan now come from the data or from `config.toml`. §4.1 lists what has been done, §4.2 the
> settings that are fixed values in `config.toml`, §4.3 what is still in the code, §4.4 the Power BI
> model, and §4.5 the method constants that may stay.

## 1. The principle

Aman Prediction is a **product**. Many insurance companies will load their own data into it and set
their own business rules.

> **The code is the same for every company. Only the data and the company's settings change.**

So the code may not contain any number, list, name or date that belongs to one company or one
dataset. A value that fits one insurer will break the next one.

## 2. Every value must be one of three types

| Type | What it is | Where it lives | Examples |
|---|---|---|---|
| **1. Derived from data** | Calculated from the company's own data on every run | Python, recalculated each run | Mature years, class list, segment columns, claim-cost CV, credibility K, the target CR suggestion |
| **2. Company setting** | A business choice the insurer makes | Company settings (`config.toml` today, a settings screen later) | Target CR, expense loadings, retention floors, alert thresholds |
| **3. Method constant** | Maths or statistics, the same for every company | Code, with a comment saying why | z = 1.645 for 90% confidence, 365.25 days per year, grid step size |

**Test for any number in the code:** "Would a different insurer need a different value?"
- **Yes, and it can be calculated from their data** → type 1.
- **Yes, and it's a business choice** → type 2.
- **No** → type 3. Document it.

A value that fits none of these is a defect.

**Exempt:** `pipeline/01_build_synthetic_data.py`. It *generates* demo data, so its constants
describe the fake company, not the product. It must never run on a customer's data.

## 3. How a company setting (type 2) must behave

The pattern is already designed in `docs/TARGET_CR.md` and `docs/CREDIBILITY.md`. Every setting
follows it:

1. **One place.** It's defined once in the company settings, and every script and every Power BI
   measure reads it from there. No copies.
2. **A default from the data** wherever possible, so a new customer doesn't face empty settings.
   Example: the admin expense default is the company's actual admin expense ratio.
3. **A check against history.** The value is labelled (e.g. Realistic / Stretch / Never achieved),
   so a manager who doesn't know the history still sees what the data says.
4. **Hard limits** that reject impossible values and typos (e.g. `93` instead of `0.93`).
5. **Recorded.** Every run logs the settings it used (`data/run_log.csv`), so every number on the
   dashboard can be traced back to its settings.
6. **Python calculates, Power BI compares** (`docs/TARGET_CR.md` §6). Python outputs don't depend on
   settings that the dashboard lets people change live.

**Later, for the product:** a settings screen with approval and a change history (who changed what,
when, old and new value). Report Server can't write data back, so this will be a small separate form
or a settings table in the customer's database.

## 4. Inventory (re-scanned 2026-12-13)

The first scan was on 2026-10-22. File and line references below are from the 2026-12-13 scan.

### 4.1 Done since the first scan

| Was | Now |
|---|---|
| `LATEST_MATURE_YEAR = 2023` | `05_segment_performance_by_year.py:35`: `last_full_year() - 1`, so it moves with the data |
| Forecast window dates in `07_forecast_seasonal.py` | Worked out from the data for Oracle. Only the synthetic profile sets `forecast_window` in config |
| `MIN_FORECAST_LR = 0.90` floor | Removed |
| Target CR 0.85 in `06_lever_allocation.py`, 0.95 in `09` | One value, `[business] target_combined_ratio`, read by every step |
| `ADMIN_RATE`, `RISK_MARGIN` repeated in scripts | `[business]`, read by every step (`admin_rate()`) |
| Credibility thresholds in 4 scripts | `[credibility]` |
| Optimizer retention, constraints and price grid | `[optimizer]`, `[optimizer.sensitivity_cases]` |
| Path to Profitability lever sizes in `06` | `[levers]`, plus per-department `[lines] levers` |
| Materiality in `10_underwriting_pnl.py` | `[variance]` |
| Fixed GLM feature list | Rating factors from `pricing_features()` (data mapping) |

### 4.2 Company settings that are fixed values in `config.toml` (type 2)

These are in the right place. Each one is an assumption or demo default until the company or the
manager sets it (`docs/MANAGER_DECISION_PACK.md`). Later they move to APEX, set per department.

| Section | Values today | Note |
|---|---|---|
| `[business]` | Target CR 0.95, admin 10% (off), risk margin 5%, premium after commission | Admin default should come from the company's actual admin ratio |
| `[credibility]` | 30/10 claims, 300/50 policies, 1082 full standard, reliability 0.70/0.30 | Design for one data-driven score: `docs/CREDIBILITY.md` |
| `[safe_zone]` | Removed 2026-12-13 | **Done:** SAFE_ZONE_STATUS follows the target (Green up to target, Yellow up to 100%, Red above; `settings.safe_zone_status`) |
| `[optimizer]` | Renewal fallback = company measured rate (2026-12-14, was 0.90), reaction cases 2.96 / 4.90 / 7.73 % of renewers lost at +10% (2026-12-14, were slopes 3/5/8 at an assumed 90% renewal; reference renewal removed), new-business reaction 1.0, floors 0.89/0.94, grid limits from the data (2026-12-14: top = retention floor in the low case, bottom = deeper of the win-back cut and the cut past which no cut pays in the high case; only the 1% step is set), decrease headroom 0.05, decrease check up to the high case (SENSITIVITY_HIGH) | Price reaction is the largest assumption (no quote data) |
| `[levers]` | Repricing cap 50%, bonus-malus 15% capped at 5%, UW 15% × 50%, claims mgmt 5%, mix 10%, month-9 glide 0.60 | Future: formulas from data (§6) |
| `[report_tiers]` | Reprice, bonus-malus, UW and claims-management wording cut-offs; SAR 10,000 high-cost claim | |
| `[large_claims]` | Quantiles 0.995 / 0.99, floor 0.90, 5 claims above the cap, 5-year window | |
| `[variance]` | 5%, 1%, 1 point | |
| `[data] motor_classes` | Three class names | **Still to do:** classes from the data; config only as an optional filter |
| `[calendar]` | Ramadan and Eid rules, Covid period 2020-03-15 to 2020-06-20 | Company setting by nature |
| `[scenarios.presets]` | "Conservative" and "Growth" | Demo defaults, decision pack D8 |
| `[report] as_of_date` | 2024-12-31 | Empty = the data's cut-off; kept on 2024 until a newer extract |

### 4.3 Still in the pipeline code: to move or derive

| Where | Today | Change to |
|---|---|---|
| `03`, `05`, `09`, `11`, `13`, `14`, `15`, `17`, `24`, `25` (`SEG` / `SEGMENT_KEYS`) | Segment = `ZONE × CLASS_DESC × POLICY_TYPE_DESC` in each script | One segment definition from the data mapping (`pipeline/contract.py`) |
| `01_prepare_real.py:209–212` | Vehicle and driver age bands, prior policy gap 400 days | `[prepare]` settings, or bands from the data's distribution |
| `07_forecast_seasonal.py:90–96` | Quality gates: bias 0.10, coverage 0.70–0.90, development tolerance 0.05, input tolerance 0.01 | `[forecast.quality]` (product defaults a company may tune) |
| `11_build_alerts.py:40–44` | Alert window 12 months, late-reporting tolerance 0.30 | `[alerts]` |
| `19_data_breaks.py:27–30` | Gap 0.25, jump 0.35, channel 20 pts, mix 10 pts | `[data_checks]` |
| `20_lines_quality.py:44–51` | Max term 2 years, ratio 100, unmatched 0.2, min 5 claims, incomplete 0.5 | `[data_checks]` |
| `26_claim_patterns.py:40–41` | Minimum effect 3%, FDR 10% | `[patterns]`, or document as method constants |

### 4.4 Power BI model

| Where | Today | Note |
|---|---|---|
| What-If sliders (`WI *` tables) | Commission and new business −100% to +100%, admin −50% to +100%, frequency −50% to +50%, inflation −20% to +50% | Ranges are product design; check they cover the optimizer grid |
| `Plan New Business Growth` | −30% to +30% | |
| `Full Cred Standard` | 100 to 1500 in steps of 50 | Default 1082 from `[credibility]` |
| `SZ Price Change`, `SZ Claims Change` | Map in steps of 5% | Display grid |
| `PTP Levers.tmdl:28` | Text "1.05x pure premium" | **Defect:** does not follow `[optimizer] target_margin`; build the text from the setting |
| `PTP_Timeline` | Milestones at months 0 / 3 / 6 / 9 / 12 | Product design (Path to Profitability horizons) |
| `measures table.tmdl:1701` | PROFIT UP / DOWN badge at ±0.5 | Fixed threshold; make it relative or a setting |

Not assumptions: the other decimals in `measures table.tmdl` are CSS sizes, comparison tolerances
(0.00001) and the P10 / P90 percentiles.

### 4.5 Method constants (type 3): keep in code, document why

| Where | Value | Note |
|---|---|---|
| `02_glm_refit.py`, `04_backtest.py` | `RARE_THRESHOLD = 30` | Statistical minimum for GLM levels |
| `04_backtest.py:65–76` | Minimum days, policies and claims; seed; 5 backtest years | Statistical minimums |
| `04_backtest.py:337` | Tweedie power 1.5 | Method |
| `07_forecast_seasonal.py:72`, `22_lines_forecast.py:54` | Horizons 3 / 6 / 12 months | Product design; could become a setting |
| `07_forecast_seasonal.py:1457`, `14_reserving.py:56` | P10–P90 band, Cape Cod 12 quarters / 3 years | Method |
| `09_profit_optimizer.py:738` | `DECREASE_K_SEARCH = 200` | Search limit |
| `17_renewal.py:42` | Window choices 1 / 2 / 3 / 5 years | Tested by backtest |
| `01_prepare_real.py` | 365.25 days per year, 30.44 days per month | Calendar facts |

## 5. Definition of done (Task 4)

- No pipeline script (except the synthetic builder) contains a business number, a year, a date, a
  class name or a segment column list.
- Every type 2 value is read from settings, has a default (from data where possible), hard limits,
  and appears in the run log.
- Every type 3 value has a comment saying why it's a method constant.
- **Proof test:** run the pipeline on a second, differently shaped dataset (e.g. the synthetic data
  with renamed classes and shifted years). It must run with no code change.

## 6. Path to Profitability (future)

> The current design (2026-12-13) is in `docs/PATH_TO_PROFITABILITY.md`. It replaces the lever sizes below.

Path to Profitability is a **future step** (`docs/TASK_PLAN.md`, Future). Its lever sizes are now
company settings in `config.toml [levers]` (per department in `[lines] levers`), but they are still
fixed shares, not worked out from the data:

| Setting | Today |
|---|---|
| `[business] target_combined_ratio` | 0.95 (was 0.85 in `06_lever_allocation.py`) |
| `[levers] reprice_cap` | Repricing uplift capped at +50% |
| `[levers] bonus_malus_share`, `bonus_malus_cap` | Bonus-malus = 15% × frequency, capped at 5% |
| `[levers] uw_severity_reduction`, `uw_realisation` | UW controls = 15% severity reduction × 50% realisation |
| `[levers] claims_mgmt_recovery` | Claims management = 5% of claims |
| `[levers] mix_share_of_gap` | Distribution & mix = 10% of the gap |
| `[levers] glide_uw_share_month_9`, Power BI `PTP_Timeline` | Timing of the levers over months 0–12 |

When Path to Profitability is picked up, these become data-driven formulas and company settings,
following the redesign notes in `docs/TASK_PLAN.md` (Future).

## 7. Where each value lives in the product: APEX or Power BI (2026-12-13)

In the product, each client edits its settings on an **APEX settings page** (per department where it
says so), the pipeline reads them on every run, and Power BI reads the ones it needs through APEX.
`config.toml` stands in for the APEX page until it is built. Every value in §4 falls into one of
three groups, plus the values that never go on the settings page (§7.4).

### 7.1 APEX settings page: the company edits, the pipeline reads

| Page section | Settings (today in `config.toml`, or in code where marked) |
|---|---|
| **Targets and costs** (per department) | `target_combined_ratio`, `premium_basis`, `include_admin`, `admin_expense_rate`, `risk_margin_rate`, `[optimizer] target_margin`, `tech_tolerance` |
| **Pricing method** | `expected_claims`, `selection_rule`, `allow_decreases`, `decrease_headroom`, `use_gender`, `use_nationality` (2026-12-14: `decrease_check_max_k` and `premium_change_min` / `max` removed, from the data) |
| **Customer reaction and renewals** (per department) | `sensitivity_cases` low / base / high (2026-12-14: `baseline_renewal` removed, the company's measured rate is the fallback), `risk_gamma`, `nb_price_reaction`, `floor_basis`, `retention_floor`, `portfolio_retention_floor`, `floor_sensitivity`, `renewal_premium_basis`, `nochange_basis`, `min_segment_policies` (2026-12-15: only with `[pricing] segment_credibility = "policies"`; the default "data" weighs each segment by credibility measured from the data) |
| **Credibility** | `[credibility]` all values |
| **Claims** | `[claims] basis`, `[prepare] ultimate_method`, `[large_claims]` (quantiles, windows, per-line overrides), `[lines] benchmark_loss_ratio`, `high_severity_claim` per department |
| **Path to Profitability levers** (per department) | `[levers]` all values, `[lines] levers` |
| **Report wording and thresholds** | `[report_tiers]`, `[variance]`, `[forecast] annual_growth_default`, `holidays` on/off |
| **Reporting period** | `[report] as_of_date`, `years`, `year_basis`, and the approval flags `year_basis_status`, `method_review_status` |
| **Data mapping** | `[data] motor_classes` (optional filter), `[zones] default_office_city`, segment columns (code today, §4.3), vehicle and driver age bands and prior-policy gap (code today, `01_prepare_real.py:209–212`) |
| **Calendar** | `[calendar] holidays`, `unusual_periods` |
| **Alerts and data checks** (admin) | Alert window and late-reporting tolerance (code today, `11_build_alerts.py:40–44`), forecast quality gates (code today, `07_forecast_seasonal.py:90–96`), data-break and other-lines quality thresholds (code today, `19_data_breaks.py`, `20_lines_quality.py`) |
| **Alert email** | `[alerts_email]` enabled, recipients, `send_when`, subject |
| **Scenarios** | `[scenarios.presets]`; saved scenarios already live in the results database (`dbo.Scenarios`) |

### 7.2 Power BI reads from APEX

Power BI needs these live, for wording, defaults, switches and labels. Most already reach it through
`dim_report_window`, written by step 12 from `config.toml`; in the product the same columns come from
the APEX settings view.

| Already read through `dim_report_window` | Still typed into Power BI: move to the settings view |
|---|---|
| `TARGET_COMBINED_RATIO`, `PREMIUM_BASIS`, `INCLUDE_ADMIN`, `CLAIMS_BASIS` | `PTP Levers.tmdl:28` "1.05x pure premium" → build from `target_margin` |
| `FULL_STANDARD_CLAIMS` (slider default), `RELIABILITY_HIGH` / `LOW` | `measures table.tmdl:1701` PROFIT UP / DOWN at ±0.5 → new setting (e.g. `[report_tiers] profit_badge`) |
| `REPRICE_CAP`, `UW_SEVERITY_REDUCTION`, `GLIDE_UW_SHARE_MONTH_9` | Price reaction case names and floors shown on cards, if shown as text (check when building APEX) |
| `REPRICE_*`, `BM_*`, `UW_*`, `CM_*`, `HIGH_SEVERITY_CLAIM` (wording tiers) | |
| `ANNUAL_GROWTH_DEFAULT` | |
| `AS_OF_DATE`, `REPORT_YEARS`, `YEAR_BASIS`, `YEAR_BASIS_STATUS`, `METHOD_REVIEW_STATUS`, `EXPECTED_CLAIMS` | |

Data-derived values in the same table (`DATA_CUTOFF`, `CURRENT_YEAR`, `TREND_FACTOR`, `MONTHS_KNOWN`, …)
stay pipeline outputs, not settings.

### 7.3 Power BI: fine to keep fixed in the model

Product design and display, the same for every company:

- What-If slider ranges (`WI *` tables, `Plan New Business Growth`, `Full Cred Standard` 100–1500).
  Its default comes from APEX (§7.2); only the range is fixed.
- Safe Zone map step of 5% (`SZ Price Change`, `SZ Claims Change`).
- `PTP_Timeline` milestones at months 0 / 3 / 6 / 9 / 12.
- Label and switch tables: `WI Bridge`, `WI Lever`, `WI Mode`, `dim_case`, `Large Claims`,
  `CD Large Claims`, `Toggle *`, `Selected Lever`, `UW_CostBuildUp`, `BM_ClaimTiers`.
- P10 / P90 percentiles, comparison tolerances (0.0001, 0.00001), format strings, CSS sizes, `textScale`.

### 7.4 Not on the settings page

- **Method constants** (§4.5, and `grid_step`, `[training] window_years = "auto"`, `[reconcile]`
  tolerances, `26_claim_patterns.py` minimum effect and FDR): stay in code or config, the same for
  every company.
- **Machine and connection settings** (`[oracle]`, output paths, `[scenarios]` service host, port and
  URLs, email sign-in): per server in `config.local.toml`, set by IT, not by business users.
