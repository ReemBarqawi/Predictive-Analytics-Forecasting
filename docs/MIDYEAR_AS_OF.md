# P1-12: mid-year as-of date (design and first findings)

Started 2026-12-02. Plan item P1-12 in `docs/IMPROVEMENT_PLAN_V2.md`. Decision M1 (user, 2026-12-02): keep the demo on 2024.
Built and tested on a copy (`data/real/backups/midyear_2026-12-02/`: pipeline copy, June 2024 cut in `raw_cut/`, `make_cut.py`).
**Ported to the real pipeline 2026-12-02** (user OK): settings, steps 05, 07, 09, 12, 13 and `[report] as_of_date = "2024-12-31"`;
backup of the files before the port in `real_before_port/`. Real run: forecast file identical, gate 151 of 151, the three
`fact_year_outlook*` files and two report-window columns added. Steps 18 (results database) not run.

## The question it answers

A company with data to **30 June 2026** (or 30 September 2026, losing money) asks:
1. How will **2026 end**? = actual January to the cut-off + forecast for the rest of the year.
2. What happens in **2027**, as a full year, and what prices does it need?

## What the model does today

| Part | Today | Problem at a mid-year cut |
|---|---|---|
| "Current year" (`settings.current_year()`) | Last calendar year the claims cover to 31 December | At 30 Jun 2026 the current year is **2025**; the six known months of 2026 are not part of any year result |
| Monthly forecast (step 07) | Starts after the last complete month, 3 / 6 / 12 months ahead | 12 months from July 2026 ends **June 2027**: no "2026 full year", and 2027 is cut in half |
| Report window (step 12) | `FORECAST_YEAR = current + 1`; already has `FORECAST_ACTUAL_MONTHS` (months of the forecast year the data covers) | The idea exists, nothing uses it |
| Segment results (05), levers (06), reserving (14), pricing (09), alerts (11) | Built for the last complete year; step 09 prices the book of the last complete year | At 30 Sep 2026 losing money, prices are advised for "2026" with nine months of it gone |

What already works and is kept: step 07 forecasts from any month end (its rolling test starts from every quarter-end), premium is the run-off of the written book plus new business, and recent claims are developed to their expected final cost (BF / chain ladder).

## Design

1. **As-of date** = `[prepare] as_of_date`, else the data's last accident date (`settings.valuation_date()`, exists).
2. **Current year = the year of the as-of date.** `current_year()` returns it with the number of complete months
   known (`MONTHS_ACTUAL`, 0 to 12). The last complete year stays available as `last_full_year()` for steps that need a
   whole developed year (reserving's mature years, segment history).
3. **Step 07 horizon = rest of the current year + the whole next year** (June cut: 6 + 12 = 18 months; September cut:
   3 + 12 = 15). The 3 / 6 / 12-month views stay; two new ones: **"Rest of year"** and **"Next year"**.
   - Tested by the same rolling method on horizons up to 24 months (the data has origins old enough).
   - Bands for months 13-24 from those tests.
4. **Expected current year = actual year-to-date (developed) + forecast for the rest of the year**: one row per line in
   a new `fact_year_outlook.csv` (premium, claims, loss ratio; actual part, forecast part, band).
5. **Next year** = the forecast's 12 months of the next calendar year. Pricing (09), What-If and the Safe Zone start
   from it, and step 09's "do nothing" book uses its totals (also closes the page 1 / page 3 gap in section 6b).
6. **Steps 05, 06, 11, 12, 14** read the current year and `MONTHS_ACTUAL`: a part year is shown as "year to date",
   and its loss ratio comes from developed claims over earned premium so far.
7. **Power BI (P1-4)**: one chart, actual to the cut-off, forecast to December, then next year, with a "today" line.

## First test result (from step 07's saved rolling test)

Forecasting from **June 2024**, the model would have expected for July-December 2024
(`fact_forecast_total_miss.csv`, 6-month totals, ratio = actual / forecast):

| | Actual ÷ forecast |
|---|---|
| Premium | **1.22** |
| Claims | **1.37** |
| Claim count | **1.35** |

Both were under-forecast, claims more than premium, so the second half of 2024 came out worse than the June forecast
said. This is the strongest check P1-12 must pass and report: the year-outlook row needs its band and this past miss
shown beside it. The rolling test uses claims as developed today, so a real June 2024 run would have known less.

## Decisions needed

| # | Question | Default proposed |
|---|---|---|
| M1 | With today's extract (ends 20 Jan 2025) the current year becomes **2025** with 0 complete months, so every page moves from 2024 to 2025 | Keep the demo on `as_of_date = 2024-12-31` (2024 complete, next year 2025) until a newer extract comes; mid-year mode is proven on the June 2024 cut |
| M2 | Prices for "next year" at a mid-year cut: next calendar year, or the next 12 months? | Next calendar year (the plan's wording; budgets are by year) |
| M3 | A part year on pages 2-5: show year to date, or expected full year? | Expected full year (actual + forecast), year to date in the detail card |

## Order of work

1. `settings`: as-of year, `MONTHS_ACTUAL`, `last_full_year()`; every caller listed (grep `current_year(`): 05, 06,
   07, 12, 13, 14, 17, 19, 20, 21, 22, 24, 25, 26, `lines_development`.
2. Step 07: horizon to the end of next year, the two new views, tests to 24 months, `fact_year_outlook.csv`.
3. June 2024 cut on a copy: policies written after the cut and claims after it removed, triangles cut at the
   quarter; run 07 and compare H2 2024 with the actual (claims in the extract carry amounts as of January 2025 and
   have no report date, so late-reported claims cannot be removed exactly: the test says so).
4. Steps 05, 06, 09, 11, 12, 14 on the as-of year; step 22 (other lines) the same.
5. Backtest gate, then Power BI P1-4.

## Progress (2026-12-02, on the copy)

Built: `settings.report_as_of()`, `current_year()` = year of the as-of date, `months_known()`, `last_full_year()`
(`[report] as_of_date` keeps a company on a complete year; the demo will set it to 2024-12-31). Step 07:
`year_outlook()` writes `fact_year_outlook.csv` (year to date, rest of year, full year, next year, each with P10-P90 from
the latest 12 past origins' misses), `fact_year_outlook_months.csv` (chart) and `fact_year_outlook_misses.csv`.
Existing forecast outputs unchanged.

**June 2024 cut, run through steps 01, 14, 02, 03, 17, 05, 07 (written-year basis):**

| 2024 | Forecast at 30 Jun 2024 | P10-P90 | Actual (full data) | Inside? |
|---|---|---|---|---|
| Jul-Dec premium | 143.8M | 120.4M - 216.4M | 208.0M | yes |
| Jul-Dec claims | 149.8M | 101.9M - 227.0M | 203.8M | yes |
| Full-year premium | 294.7M | 271.4M - 367.4M | 358.9M | yes |
| Full-year claims | 294.1M | 246.2M - 371.3M | 348.7M | yes |
| Full-year loss ratio | 99.8% | 87.4% - 116.1% | 97.2% | yes |

The loss ratio was close; premium and claims were under-forecast by about 20% for the year (July-December sold far more
than the first half suggested). Past misses are mostly under-forecasts (median actual / forecast: rest of year premium
1.12, claims 1.30; next year 1.18 / 1.42), from the 2020-2022 growth years, so the ranges sit mostly above the forecast.
2024's July-December actuals are still partly estimated (claims seen to January 2025). Also seen: 2023's expected final
claims at June 2024 (498.7M) were 10.7% above today's (450.5M).

**Other steps (2026-12-02, on the copy):** step 05 treats a part year as never mature (`last_full_year() - 1`); step 09
at a part year prices the 12 months written to the as-of date, labelled the current year, for next year (June 2024 cut:
policies written 30 Jun 2023 - 30 Jun 2024, 572,876 motor policies, priced for 2025; FGA and Marine the same); step 12
adds `AS_OF_DATE` and `MONTHS_KNOWN` (last columns); step 13 checks step 09's book against those same 12 months at a part
year. Steps 06, 11 and 14 need no change (06 uses the part year's rates; 11 works on monthly windows; 14's Cape Cod already
handles a young year). June 2024 cut: whole chain runs, gate 143 of 143 pass.

**Demo unchanged (full data, `[report] as_of_date = "2024-12-31"`):** the copy reproduces today's real outputs exactly
(segment results, reserving, forecast 3/6/12 months, all 258 optimizer rows: 0 difference), gate 151 of 151 pass; the
only additions are the two report-window columns and the `fact_year_outlook*` files (2025: premium 349.2M, claims 370.3M,
loss ratio 106.0%, P10-P90 claims 296.5M to 579.1M).

Open: the manager question (forecast as is or corrected by the past median miss, decision pack C9); bands for monthly
rows beyond 12 months; Power BI P1-4 in Desktop (`powerbi/P1-4_YEAR_OUTLOOK.md`). Step 18 needs no change: it loads only
the official alerts for the paginated report, and Power BI reads the new files from the CSV folder.
