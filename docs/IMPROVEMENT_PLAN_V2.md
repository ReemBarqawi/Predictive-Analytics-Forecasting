# Improvement plan v2: after the demo (2026-11-22)

The demo is done. This plan takes the manager's feedback, checks each point against how the model is built today,
adds what is missing to make the report a decision tool, and carries over what is still open from
`docs/MODEL_IMPROVEMENT_PLAN.md` (v1, items A–H).

**Ratings used below**

| Field | Scale |
|---|---|
| **Impact** | ★ to ★★★★★: how much it changes what the manager can decide or trust |
| **Effort** | S (≤ 1 day), M (2–5 days), L (1–2 weeks), XL (more, or needs someone outside the team) |
| **Priority** | **P1** before the next showing · **P2** next phase · **P3** later / needs outside input |
| **Source** | **M** = manager's point · **A** = added by this plan · **V1** = carried over from v1 |

## 1. Overall rating

| | Now | After P1 | After P2 |
|---|---|---|---|
| Model and numbers (forecast, reserving, pricing) | 7.5 / 10 | 7.5 | 8.5 |
| Report as a decision tool (flow, clarity, print, scenarios) | 5 / 10 | 7.5 | 9 |
| Fit to the real use case (a company in mid-year asking about the rest of the year and next year) | 3 / 10 | 6 | 9 |
| **Overall** | **5.5 / 10** | **7 / 10** | **9 / 10** |

The model work (v1) is strong and tested. What holds the report back is presentation and fit: it explains itself too
little, the page order breaks the story, scenarios do not travel between pages, it cannot be printed cleanly, and it
only works when the data ends on a complete year. The manager's points are mostly about these things, and they are
right.

## 2. Answers to the manager's questions (checked in the code)

| Question | Answer today | What changes |
|---|---|---|
| **Are the expenses from a verified warehouse column?** | **Half.** Commission comes from the warehouse (`COMMISSION` per policy; 1.6% of motor policies have none). Admin expense is **not** from data: a flat **10% of premium** set in `config.toml` (`admin_expense_rate`), the same for every line | P1-1, P2-4: remove expenses from the forecast headline; show commission as "from data" and admin as "assumed"; ask finance for the real admin rate per line |
| **Does the repricing engine ever suggest a decrease (e.g. −3%)?** | **No.** The engine can test −10% to +50%, but the rule in use (`selection_rule = "reach_target"`) gives "no increase when already under target", so a profitable segment is held, never cut. Also a small inconsistency: `config.toml` says the minimum is −20% but the code fixes the grid at −10% | P1-9: let a segment well under target take a decrease when it brings back more customers and keeps the target (a "grow" rule), and read the grid limits from config |
| **Does the solution include renewals and new business?** | **Yes, partly.** The premium forecast is renewals + new business (v1 B1). The optimizer's next-year book is renewals + new business (v1 E4), but new business is assumed to react to price like renewers, and the retention floors apply to renewers only. **No page shows the split**, so the user cannot see it | P1-10: a "Renewal / New business" split on every page that has a book; P2-8: separate settings for new business |
| **What is "ultimate claim"?** | Paid + outstanding (case reserve) + **claims still to come** (IBNR, Bornhuetter-Ferguson). No recoveries deducted | P1-6: rename it "Expected final claims" and show paid / outstanding / still to come / recoveries in the tooltip |
| **Claim cost = estimate − paid + recovery?** | Today: claim cost = paid + outstanding, where outstanding = estimate − paid, so it equals the **estimate**; recoveries are **not** deducted (gross; 2021–23 later recovered 4–6%) | **Needs one confirmation** (P1-11): as written, *estimate − paid* is only the outstanding part, and *+ recovery* would raise the cost. The usual net definition is **paid + (estimate − paid) − recovery = estimate − recovery**. Confirm which is meant |
| **Can the model work in mid-year (June 2026: rest of 2026 and 2027)?** | **No.** The current year is always "the last calendar year the claims cover fully" (`current_year()`), so a cut-off of 30 June 2026 would make 2025 current and forecast 2026 as a whole year, ignoring the six months already known | P1-12 (the most important item in this plan) |
| **Large claims: remove or weight?** | Built and tested (v1 C4): the 99.5th percentile (SAR 63,000) holds 5.1% of claims cost; capping and reloading them scored slightly better (14.2% against 15.3% error, within the test's own uncertainty), so it stays off. Pricing caps large claims for the other lines only | P2-6: a page switch "with / without large claims" so the manager sees their effect, and a weight setting for pricing (the forecast keeps what tests best) |
| **Safe Zone shows +5 when the optimum is +7** | Confirmed: the matrix columns are steps of 5%, the star goes to the nearest column | P1-15 |

## 3. New report flow

The story the report tells, in order. Every page leads to the next one, and each answers one question.

| # | Page | Question it answers | Replaces |
|---|---|---|---|
| 1 | **Forecast** | Where are premium and claims heading for the rest of this year and next year? | Forecast |
| 2 | **Expected profitability** | At today's prices, which lines and zones will make or lose money? | Profitability (current values move to 2a) |
| ~~2a~~ | ↳ *Current year* (dropped 2026-11-25: the page 2 detail card shows current and expected side by side) | How did we actually do this year so far? | the "current value" part of Profitability |
| 2b | ↳ *Claims drivers (sub-page)* | Is it more claims or dearer claims? (claim count, cost per claim, frequency per car) | cards moved off the Forecast page |
| 3 | **Optimal price** | What price change per segment fixes it, with renewals and new business shown apart? | Optimal |
| 4 | ↳ **What-If (sub-page)** | What if we choose differently, and what if the market moves? Save it as a scenario | What-If |
| 5 | **Safe Zone** | How much room is there around the optimum, for the saved scenarios too? | Safe Zone |
| 6 | **Action plan / Path to Profitability, Alerts** | What do we do, by when? | unchanged, read the selected scenario |
| 7 | **Print pack** (paginated) | One document with the story above, for the chosen scenario | new |

A **Scenario** slicer (P1-17) sits on every page from 2 to 7. "Model recommendation" is the default scenario.

## 4. Items by page

### Page 1: Forecast

| # | Item | Src | Impact | Effort | Pri |
|---|---|---|---|---|---|
| P1-1 | **Headline without expenses.** The cards show premium, claims and **technical result = premium − claims** (and loss ratio), so every card adds up from the numbers on the page. Expenses leave this page; they appear only on Expected profitability, labelled "commission (data) + admin (assumed 10%)". One line under the cards says so | M | ★★★★★ | S | P1 |
| P1-2 | **Move expected claim count and cost per claim** to the Claims drivers sub-page (2b), where they explain the claims (more claims vs dearer claims, per car) | M | ★★★ | S | P1 |
| P1-3 | **"How the model sees it" detail tab**, hidden by default (button, as the existing open/close bookmarks): the forecast split into its parts on the same line chart: renewals vs new business, the season pattern (monthly index), the trend factor (1.094) with its frequency and severity parts, the method chosen this run and its tested error at 3 / 6 / 12 months. All already written by step 07; only the visuals are new | M | ★★★★ | M | P1 |
| P1-4 | **Year-to-date + rest of year + next year** on one chart once P1-12 exists: actual to the cut-off, forecast to December, then next year, with a vertical "today" line | A | ★★★★★ | M | P1 (after P1-12) |
| P1-5 | **Forecast vs actual tracker**: when a newer extract arrives, show how the last run's forecast did month by month. Builds trust over time, and the manager can see when to stop trusting it | A | ★★★★ | M | P2 |

### Page 2: Expected profitability (+ sub-pages)

| # | Item | Src | Impact | Effort | Pri |
|---|---|---|---|---|---|
| P1-6 | **Rename and explain "ultimate claims"** → "Expected final claims". Tooltip / data label: paid, outstanding, still to come (IBNR), recoveries, and the basis (gross). Same wording in every page and the glossary | M | ★★★★ | S | P1 |
| P1-7 | **Page leads with next year at today's prices** (expected profitability); the current year is shown beside the expected year in the detail card (sub-page 2a dropped, 2026-11-25) | M | ★★★★ | M | P1 |
| P1-8 | **Replace the zone × line matrix.** Today each cell holds many values and no direction. Replace with (a) a **heat map of one value** (profit/loss in SAR, picked by a switch: profit, loss ratio, premium) with zone rows × line columns, and (b) a **"from premium to result" bar** for the selected cell, read left to right: premium → claims → commission → admin → result. Details in the tooltip, not in the cell | M | ★★★★ | M | P1 |
| P2-4 | **Expenses from data.** Admin expense from the general ledger / finance per line instead of 10%; commission already from data. Until then each expense figure carries "data" or "assumed" | M+V1 | ★★★ | M | P2 (needs finance) |

### Page 3: Optimal price

| # | Item | Src | Impact | Effort | Pri |
|---|---|---|---|---|---|
| P1-9 | **Allow decreases.** New rule option: a segment well under target may take a decrease (down to the configured minimum) when it gains profit through more customers and stays under target. Show it as "Grow" beside "Fix" and "Hold". Read the grid limits from `config.toml` (today −10% is fixed in code). Gated on the same backtest as every change | M | ★★★★ | M | P1 |
| P1-10 | **Renewals and new business shown apart** (scope set by the user 2026-12-07: no slicer or section on the pages). The Forecast premium card's tooltip gives the split (`FC Premium Explain`); every HTML card that breaks premium down shows Renewals and New business as their own rows under Premium: Optimal price (`Rec KPI Card HTML`), What-If (`WI Impact HTML Body`), Safe Zone (`Safe Zone Card HTML Body`), Expected profitability detail (`Exp Detail Card HTML`). Values from step 09 (`renewal_premium` / `nb_premium`); the current year's column shows a dash (no split of the actual book in the model). **Done in the model 2026-12-07** (backups and scripts: `data/real/backups/renewal_split_2026-12-07`). Same day, the optimizer's no-change motor renewals were aligned to the Forecast page (`[optimizer] renewal_premium_basis = "forecast"`): step 07 writes each segment's renewal premium (`fact_renewal_forecast.csv`), step 09 scales each segment's renewing book to it (`fact_renewal_alignment.csv`; the measured renewal rate still sets the price reaction). Motor no change 337.25M -> 330.69M (renewals 58.56M -> 52.00M, = Forecast); base-case prices unchanged, 3 of 258 low-case prices moved 1-2 pts; gate 164/164. Then: the premium tooltip shows only Renewals and New business (other lines' renewals from step 09), and step 24 fills a segment without a renewal rate with its book's measured rate as step 09 does (it used baseline_renewal 90%, which cut Marine Cargo's new business by 1.11M). Tooltip and every card now read 366.09M = 57.90M renewals + 308.19M new business; gate 164/164, no price moved | M | ★★★★ | M | P1 |
| P2-8 | **New business has its own price reaction and floor** (today: like renewers; floors on renewers only). Settings per book, shown as low / base / high like the renewers' (no quote data, still an assumption) | M+V1 | ★★★ | M | P2 |
| P3-1 | **A price inside each segment** (v1 H5): risk-based relativities per policy from the GLM | V1 | ★★★ | L | P3 (manager) |

### Page 4: What-If (sub-page of Optimal)

| # | Item | Src | Impact | Effort | Pri |
|---|---|---|---|---|---|
| P1-13 | **Two slider sections.** **(1) Your decisions:** price change, commission change, admin change, new-business growth; free range, the user can type any value. **(2) Market and claims conditions:** claim frequency trend, claims inflation, customers' price reaction (low / base / high). Section 1 stays fixed while section 2 moves, so the user sees how **their** plan holds up when the market changes. A small table under the bridge: the plan's result at section 2's low / base / high ("stress test") | M | ★★★★★ | M | P1 |
| P1-14 | **Replay last year: actual claims fixed.** In replay the claims happened, so they stay at the actual figure; the section 2 sliders are greyed out; only the user's decisions change the result. Confirm whether customers lost to a price change should take their actual claims with them (option B) or not (option A: claims fixed, simplest to read) | M | ★★★ | S | P1 |
| P1-16 | **Save the scenario** (see cross-page P1-17): a "Save as scenario" action with a name, so the choice reaches every other page and the print pack | M | ★★★★★ | L | P1 |

### Page 5: Safe Zone

| # | Item | Src | Impact | Effort | Pri |
|---|---|---|---|---|---|
| P1-15 | **Exact optimum on the matrix.** Add the optimum's own column (e.g. +7%) between the 5% steps, or use 1% columns around the optimum (±5 points) and 5% steps beyond. The star sits on the real value, never rounded | M | ★★★★ | S | P1 |
| P1-18 | **Saved scenarios as tabs/buttons**: selecting a scenario marks its price on the matrix and shows its result beside the optimum's | M | ★★★★ | M | P1 (with P1-17) |

## 5. Across all pages

| # | Item | Src | Impact | Effort | Pri |
|---|---|---|---|---|---|
| **P1-12** | **Mid-year as-of date (the main use case).** As-of = the data's cut-off, any day (e.g. 30 June 2026). The current year becomes the year of the cut-off: **actual year-to-date + forecast for the rest of the year = expected full year**, then next year. Claims for the months so far developed as today (BF); premium for the rest of the year from the renewals that fall due (known from the book) + new business. Steps 05, 07, 09, 11, 12, 14 move from "last complete year" to "year of the cut-off". **Tested by cutting the Oracle data at 30 June 2024**: the forecast for H2 2024 is compared with the actual H2 2024 (the data has it), which is also the strongest proof we can show the manager | M | ★★★★★ | XL | P1 |
| **P1-17** | **Saved scenarios across pages.** Power BI cannot write data back by itself, so a scenario is stored as a row in a database table (name, author, date, every slider value) through **APEX** (the product architecture already has Power BI reading through APEX). The What-If page sends its values with a "Save" link to an APEX form; every page has a **Scenario** slicer; measures read the chosen row's values. Demo fallback while APEX is not ready: a scenarios table in `settings_db.py` + 3–5 preset scenarios (Model recommendation, Conservative, Growth) | M | ★★★★★ | L | P1 |
| **P1-24** | **The client's data never leaves the client's database** (section 5a). The pipeline runs inside the client's network on a read-only account to the DTWCDE views; every file a step writes today (`data/raw`, `02_facts/*.csv`) becomes a table in a product schema in the client's Oracle; raw extracts sit in staging tables cleared after each run; Power BI and APEX read the tables. One read/write module for every step with a `files` / `database` setting (files stay for development and the made-up-company tests); each step switched only when both modes give identical results. Interim safeguards now. Without this, most companies cannot accept the product | A | ★★★★★ | L | P1 |
| **P1-25** | **Commission: one company setting, every number follows it (manager, 2026-11-26; section 6g).** With commission: full premium, and commission deducted as an expense in every result, ratio, price and alert. Without commission: premium after commission everywhere, and commission never shown or deducted. No page may mix the two. Every output that shows commission or admin (Power BI visuals, Deneb, paginated reports, the alert email and other HTML, mockups) shows it when the setting is "with" and drops it with no gap when "without" (user, 2026-11-30). Admin follows the same rule with its own setting (`include_admin`); both are company settings, no live page switch. The pipeline already has the commission switch (`[business] premium_basis`); Power BI does not follow it yet, and page 2's result breaks the rule today | M (manager) | ★★★★★ | M | P1 |
| P1-11 | **Claim cost definition (net of recoveries)**, after the manager confirms the formula (section 2). Recoveries are in the extract (`RECOVERY_AMT`); the switch exists in principle (decision B3). Affects reserving, forecast, pricing: a full re-run and gate. **Switched on 2026-12-08** (manager formula, option A, received recovery; `docs/RECOVERIES_PLAN.md` section 7): gate 165/165; motor 2024 claims 348.93M -> 345.14M; no base-case price moved; Critical alert -> Warning. Power BI the same day: `Recoveries` from the pipeline, IBNR adds it back, Claims drivers card and cost build-up show Paid + Outstanding + IBNR - Recovery once | M | ★★★★ | M | P1 |
| P1-19 | **A clearer measure than combined ratio.** Lead with **profit / loss in SAR** and **"out of every SAR 100 of premium"**: claims X, commission Y, admin Z, **result W** (a 100% bar). CR stays in the tooltip and the detail. The same three figures on every page: premium, result (SAR), result per SAR 100 | M | ★★★★★ | M | P1 |
| P1-20 | **Print-ready.** Every page laid out for A4 / letter landscape (no scroll, no hidden-only content, slicer state written on the page: as-of date, scenario, lines). Plus a **paginated print pack** (Report Builder, like `Management Alerts.rdl`) in the page order of section 3, for the chosen scenario, with a one-paragraph summary per page | M | ★★★★ | L | P1 (layout) / P2 (pack) |
| P1-21 | ~~Renewals and new business in every model and page~~ **Dropped 2026-12-07** (user): no business-type dimension or slicer; the split stays in the tooltip and the HTML cards (P1-10) | M | ★★★★ | M | P1 |
| P2-6 | **Large claims** (*rules and the 5-year spread built 2026-11-24, decision pack C7; the Power BI part still to do: the page must show all claims first and "without" only as claims - LARGE_CLAIMS + LARGE_SPREAD*): a threshold setting per line (default from the data: the 99.5th percentile), a page switch "with / without large claims", and a weight for pricing (large claims spread over 5 years instead of their year). The forecast keeps the option that tests best (today: raw) | M | ★★★ | M | P2 |
| P1-22 | **"How is this calculated" on every card** (A): the tooltip states the formula with the numbers (e.g. *Result = 349.2M − 357.0M = −7.8M*). This fixes the "numbers don't match" complaint for good | A | ★★★★★ | M | P1 |
| P1-23 | **Glossary page** (A): 15–20 terms the report uses (expected final claims, still to come, technical result, renewal, new business, scenario, P10–P90), one sentence each | A | ★★★ | S | P1 |
| P2-9 | **Compare scenarios side by side** (A): two or three saved scenarios in one table (premium, customers, result, per SAR 100) | A | ★★★★ | M | P2 |
| P2-10 | **Budget vs forecast** (A): load the company's plan / budget per line and show forecast against it; the first question a mid-year management meeting asks | A | ★★★★ | M | P2 |
| P2-11 | **Auto summary text per page** (A): two sentences written from the numbers ("Motor is expected to lose 7.8M next year, mostly in Central Private TP…"), so the printed pack reads on its own | A | ★★★★ | M | P2 |
| P2-12 | **Net of reinsurance view** (V1 F1 / D1): premium and claims after reinsurance, as finance reports profit | V1 | ★★★★ | L | P2 (needs reinsurance data) |
| P3-2 | **Live data through APEX** (V1 architecture): the client's warehouse instead of a backup, so the as-of date moves every month and P1-5 tracks itself | V1 | ★★★★★ | XL | P3 |
| P3-3 | **IFRS 17 view** (A): the result shown as insurance service result, if finance reports on it. Ask finance first | A | ★★★ | L | P3 |

## 5a. Client data handling (P1-24)

**The problem.** Today the extract copies policy, claim and vehicle rows out of the client's Oracle into files
(`data/raw/*.parquet`, `02_facts/*.csv`). Chassis numbers are hashed and birth dates leave only as ages, but the files
still hold full policy, claim and premium detail per customer, with no access control, audit trail or encryption.
Saudi Arabia's Personal Data Protection Law (enforced since September 2024), the regulators' cyber rules and most insurers'
data classification expect such data to stay in controlled systems. The manager's "warehouse only" rule points the same way.

**The fix, in order**

| Step | What | Size |
|---|---|---|
| 1 | **Interim safeguards (now):** encrypt the data folder (BitLocker), access for the user's account only, delete the raw extracts after each run, stop extracting columns nothing uses (e.g. vehicle make and body type, until a step uses them) | S |
| 2 | **One read/write module** (`pipeline/store.py`): `read_table(name)` / `write_table(name, df)`, backend set in config (`[store] backend = "files"` or `"database"`). Every step goes through it; no step names a path | M |
| 3 | **Database backend:** a product schema in the client's Oracle (`AMAN_*` tables), staging tables for the raw extract cleared after each run, results written in place of CSVs. Steps switched one at a time; each must give identical results on both backends (checked by the reconcile gate and the made-up-company scenarios) | L |
| 4 | **Power BI and APEX read the tables.** Power BI already reads every CSV by column name (v1 G8), so each query changes its source only. Step 18 and `settings_db.py` already write to a database | M |
| 5 | **Run inside the client's network**, on their server, under a read-only account that sees only the DTWCDE views (see `docs/NON_WAREHOUSE_SOURCES.md`) plus write access to the product schema. Support is given by looking at the client's report, never by copying their data | M |

**Checklist for each client (before any extract)**

| # | Ask the client | Why it matters |
|---|---|---|
| 1 | Your data classification policy: how are policy, claim and customer data classified? | Decides whether any copy outside the database is allowed at all |
| 2 | May an outside party process this data inside your network? Is a data processing agreement (DPA) or NDA required? | Legal basis for us to run the product |
| 3 | Can you provide a server inside your network to run the pipeline (Windows or Linux, Python 3.11, about 16 GB RAM, about 50 GB disk)? | The pipeline must run where the data is |
| 4 | Can you create a product schema in your Oracle (or another approved database) for staging and results? | Replaces the CSV files |
| 5 | Can you create a read-only service account that sees only the warehouse views we need? | Least access; the warehouse-only rule |
| 6 | Are the views in `docs/NON_WAREHOUSE_SOURCES.md` (or their equivalents) available in your warehouse? | Everything must come from the warehouse |
| 7 | Which personal fields must never leave the source system (national ID, names, phone, chassis, birth date)? Must hashing or ages be done in the view? | Data minimisation; we already hash the chassis number and use age only |
| 8 | Is remote access allowed for support (VPN, screen sharing), or on-site only? | Decides how we install and support |
| 9 | Who may see the report (roles), and must access be logged? | Power BI / APEX roles and audit |
| 10 | How long may results and models be kept, and who deletes them at the end of the contract? | Retention and exit |
| 11 | Must the data stay in Saudi Arabia (no cloud, or only an approved cloud region)? | Rules out tools or hosting outside the country |
| 12 | Does your security team need to review the product first (code, packages, network access)? Do the pinned packages and the TimesFM model download need approval or an offline copy? | TimesFM is downloaded from Hugging Face; an offline copy may be required |

## 6. Carried over from v1 (still open, still fits)

| v1 | Item | Fits the new plan because | Pri |
|---|---|---|---|
| G4 | **Manager review of the decision pack** (`docs/MANAGER_DECISION_PACK.md`): target CR, price reaction, floors, renewal window, expenses, gross vs net | Every price on pages 3–5 depends on A1–A4; this meeting can answer section 2's questions too | P1 |
| B3 (pack) | **Recoveries, report and close dates** (DBA) | Needed for P1-11 and the paid / outstanding tooltip (P1-6) | P1 |
| C3 (pack) | **Premium needed to reach the target** line on the Forecast page | Fits P1-3's detail tab as one line; manager to say yes / no | P2 |
| H5 | **A price inside each segment** | = P3-1 | P3 |
| A9 (pack) | **GLM or LightGBM** inside segments | Report shows the GLM; decide once | P2 |
| F1 / F2 / F3 | **DBA questions:** Fire 2026 rows, FGA 2024 policies, Cargo and Liabilities triangles, Medical claims | The other lines' figures on every page | P3 (DBA) |
| D1 / D2 (pack) | **Other lines: gross vs net, benchmark loss ratios, trend, price reaction** | = P2-12 plus settings | P2 |
| D3 (pack) | **Lever wording and sizes per department** ("Mandatory garage list" on Fire) | Shows on the printed action plan, so it matters more now | P2 |
| H12 | **Reserving: the 2023 break** (actuary) | Affects expected final claims shown on page 2 | P2 |
| B2 | New business by channel | Switches on by itself for a company with stable channels; nothing to do | — |
| A1 | **A newer data backup** | Makes P1-12 real instead of simulated (cut at June 2024) | P2 |
| E1 (pack) | Alerts email recipients | Unchanged | P3 |

## 6a. To solve: the "Unspecified" zone (found 2026-11-25)

**Why it exists.** Power BI's `dim_zone_summary` query always adds an "Unspecified" zone by hand (step `WithUnspecified`),
so that a row with no office shows by name instead of (Blank). Steps 01 and 21 use that name for such rows.

**What was found**

| Check | Result |
|---|---|
| Rows in Power BI filed under "Unspecified" | **None**: no segment, price or claim rows |
| Zone column of every result file | Only Central, Western, Eastern, Northern, Southern |
| Other lines' claims kept that matched no policy | 0 of 2,337 |
| Claims with no office name | **384** of 764,021 motor claims (SAR 5.1M expected final cost), 321 of them from 2008. Power BI's claim table holds 12; they fall under **(Blank)**, not "Unspecified", because the claim table links to a zone by office name |
| Can they be given a zone? | 292 of the 384 match a policy that has one (Western 285, Central 4, Eastern 3); 92 match none |

**To do (P2, effort S)**

1. Give a claim with no office name its policy's zone, and file the rest under "Unspecified" (a pipeline rule for any company).
2. In `dim_zone_summary`, list "Unspecified" only when a row really uses it. Do this after 1, or the 12 claims show as (Blank).
3. Report how many rows each run leaves without a zone (`13_reconcile.py`), so a client with bad office data sees it.
4. Check that the zone slicers no longer show "Unspecified" or (Blank).

Until then the expected result matrix leaves out any zone, and any line, with no expected premium (`Exp Cell` and
`segment_grid.vega.json`). Other slicers and visuals still list "Unspecified".

**Built 2026-12-10**

- The 384 claims all had a policy-year that matched no policy. 292 of them carry a policy number the company wrote in
  another year. Step 01 now gives such a claim the office of its policy number when every year of that number has the
  same office (`zone_mapping.office_from_policy_number`). The rest get the office "Unspecified".
- A second cause turned up: Power BI's other-lines claim copy (step 12) looked up the office by the claim's own policy
  number, so claims matched by step 20's second rule (`MATCHED_POLICY_NO`) had none. 9 Marine Cargo 2024 claims showed
  as (Blank). Step 12 now uses the matched policy, and a claim that matched none gets "Unspecified".
- A third cause, found by the new step 13 check: dim_zone held only motor's offices, so 28 Liabilities claims sold at
  passport offices (Taif, Buraidah, Tabuk) had no zone. dim_zone now adds the offices only the other lines use, mapped
  like motor's (`zone_mapping.with_line_offices`, in steps 01 and 12): 96 to 102 offices. One of them is named "Test"
  (other lines' extract), mapped to the head office: a data question for the DBA.
- dim_zone holds an "Unspecified" office (zone and region "Unspecified", no location) only when a file Power BI links
  to a zone uses it (`zone_mapping.REPORT_ZONE_FILES`). Step 01 adds it when a policy or claim uses it, and step 12
  settles it on the report's own files. `dim_zone_summary` no longer adds it by hand, and keeps one row per ZONE.
- Step 13 checks that every claim in the report copies has an office that is in dim_zone, and that dim_zone lists
  "Unspecified" exactly when the report uses it. It also reports the number of claims and segment rows with no zone
  (group "zones" in `fact_reconciliation.csv`).
- Power BI: paste the new `dim_zone_summary` query (`powerbi/one_data_source/queries/dim_zone_summary.m`) in Desktop's
  Advanced Editor, then refresh.

## 6b. Status check (2026-11-25)

Checked in the open `clean model.pbix` (measures), its page layout as saved 2026-11-24, the user's page 2 screenshot and
the pipeline code. Not checked: print layout and how each page looks today.

| Page | Done | Still open |
|---|---|---|
| 1 Forecast | P1-1, P1-2 (cards off the page), P1-3 | P1-4 and P1-5 (need P1-12); C3 target line is a manager question |
| 2 Expected profitability | P1-7 and P1-8 (matrix, detail card, region chart), cards aligned with page 1 (user to swap the fields) | P1-6 wording on the card, P1-19 per SAR 100, sub-page 2b (2a dropped), P2-4, zone issue 6a, large-claims switch (P2-6) |
| 3 Optimal price | P1-9 in the pipeline and model (2026-12-07, see 6h); P1-9 visual: `Rec Action` in the Rec KPI card (2026-12-10) | P1-10, P2-8. Its "if we do nothing" now uses the Forecast totals (2026-12-09, see below) |
| 4 What-If | Replay mode; P1-13 and P1-14 in the model (2026-11-29, `docs/WHAT_IF_REPLAY.md`, mockup `docs/mockups/page4_what_if.html`): two slider sections, new-business growth slider, wider ranges, stress table, replay claims fixed (option B, decision pack D6) | Page layout in Desktop (steps in `docs/WHAT_IF_REPLAY.md`); P1-16: Save link built, APEX page to do (`docs/SCENARIOS.md`) |
| 5 Safe Zone | P1-15 (the optimum has its own column); P1-18 (2026-12-06/07: picked plan or What-If sliders marked at their exact cell, red border, beside the optimum's green one; subtitle gives both results; `docs/SCENARIOS.md`; unused `SZ Choice *` / `SZ Opt *` fields removed from the map 2026-12-08) | - |
| 6 Action plan, Alerts | unchanged by plan | read the scenario (P1-17); D3 wording |
| 7 Print pack | - | P1-20 |
| All | P1-22 in part (Forecast); P1-17 basic (2026-11-29: `dbo.Scenarios`, presets, step 27, `dim_scenario`, What-If reads it; `docs/SCENARIOS.md`) | P1-11 (manager), P1-12, P1-17 (APEX page, other pages reading the scenario), P1-19, P1-21, P1-23 glossary, P1-24 |

**Page 2 against page 1.** Each line's expected premium and claims on page 2 now equal the Forecast page (12 months); the
pricing book only shares them between zones and types (`Exp Premium Factor`, `Exp Claims Factor`). Result -68.3M with admin (-26.0M without, see below), was
-54.4M on the pricing book. **To do:** Optimal price, What-If and Safe Zone still start from the pricing book (claims
412.3M against 422.2M on page 1; largest gaps Fire +7.8M, Engineering +5.1M, Liabilities +2.8M, Motor -5 to +4M by class),
because steps 21/24 price the other lines with large claims capped and no forecast, and motor's classes are split
differently. Reconcile in the pipeline (step 09's no-change book to the forecast totals), not in DAX: it changes the
recommended prices, so it needs the backtest gate.

**Done 2026-12-09: pages 3-5 start from the Forecast totals.** With `[optimizer] nochange_basis = "forecast"` (demo
default, manager to confirm; `"book"` = as before), step 09 sets each class's no-change book (renewals + new business at
today's price) to the Forecast page's next 12 months, premium and claims, with large claims as their spread, as page 1
shows them (`align_to_forecast`). Premium: the class's new business = forecast premium less its renewals, so P1-10's
renewal figure stays as it is; renewals are scaled down only if they alone exceed the forecast (no class on Oracle). Claims:
one factor per class on every policy's expected claims and technical price, so the model still shares the claims between
segments and policies. Record per class: `fact_forecast_alignment.csv`. The gate (step 13) checks each class's no-change
premium and claims against page 1, and divides its pricing-book checks by the class factors.
On Oracle (as of 2024; 12M), all 9 classes match page 1:

| Class | Premium before → after (M) | Claims before → after (M) | Claims factor |
|---|---|---|---|
| Motor Private | 259.46 → 266.72 | 281.49 → 289.31 | 1.00 |
| Motor Commercial | 41.53 → 37.23 | 52.22 → 46.89 | 1.00 |
| Motor Rent a Car | 29.70 → 26.74 | 37.60 → 34.06 | 1.01 |
| Engineering / Fire / General Accident | unchanged | 1.35 / 4.45 / 0.47 → 1.39 / 4.20 / 0.44 | 1.03 / 0.94 / 0.92 |
| Liabilities | unchanged | 0.97 → 0.40 | 0.41 |
| Marine Cargo / Marine Hull | unchanged | 3.94 / 1.12 → 3.43 / 0.51 | 0.87 / 0.45 |

Motor's total premium was already equal (330.69M); only its split by class moved (new business follows each class's
forecast). Its claims are 371.31M → 370.26M. The other lines' claims come down most (FGA 7.24M → 6.43M, Marine 5.06M →
3.94M). Their pricing book used a credible developed loss ratio with large claims capped. The forecast (step 22) is lower
for Liabilities and Marine Hull. **Prices:** 4 of 258 segment-case prices move, all motor in the "low" case, each +1
point (Central Rent a Car TP and Comprehensive, Southern Commercial TP and Comprehensive). Base and high are unchanged.
FGA and Marine hold at 0% (all under target, as before). Gate 183 of 183 checks pass. Before-run copies are in
`data/real/backups/nochange_forecast_2026-12-09`. Power BI: refresh only. Page 2's `Exp Premium` / `Exp Claims` read
the same no-change book, so pages 1-5 show one figure per class.

*Superseded by section 6g (manager, 2026-11-26).* **Expenses on page 2 (user decision 2026-11-25).** Commission only, deducted from the premium; the assumed admin is left out of
page 2 for both years. Result -26.0M (2024 on the same basis: -69.3M). Alerts, Optimal price, What-If, Safe Zone and the
95% target still include admin 10%, because it changes recommended prices. Confirm with the manager, and with the DBA that
`VUW_TOTAL_PREM` is before commission.

## 6h. P1-9 decreases ("Grow"), 2026-12-07

**Built.** Step 09 reads the price grid from `config.toml` (`[optimizer] premium_change_min` / `premium_change_max` /
`grid_step`; was fixed in code at −10% to +50%). With `selection_rule = "reach_target"` and `[pricing] allow_decreases =
true`, a segment whose no-change combined ratio is at least `decrease_headroom` (5 points) under the target may take the
decrease with the most profit, if it keeps the retention floors, stays under target and earns more than at no change
(`binding_constraint = "grow"`). A small segment takes its group's decrease only if it earns it on its own figures,
otherwise it holds. Power BI: `Rec Stopped By` explains "grow"; new measure `Rec Action` = Fix / Hold / Grow (one
segment) or "Fix n · Hold n · Grow n" (several).

**Visual (2026-12-10).** `Rec KPI Card HTML` shows `Rec Action` in its "Recommended price change" box: one segment
gets a tag beside the % (FIX · price up, amber; HOLD · no change, grey; GROW · price down, more customers, green);
several segments get a line under it, "By segment: Fix n · Hold n · Grow n" (all segments on Oracle: Fix 18 · Hold
68 · Grow 0). Edited in Desktop (`Desktop\DSS prediction.pbix`, not yet saved or published); before-copy, script and
the measure's before/after DAX in `data/real/backups/rec_action_card_2026-12-10`. The repo's
`powerbi/model/tables/measures table.tmdl` is behind Desktop for this measure (no P1-10/P1-11 rows yet), so it was
not patched.

**Demo defaults (manager question 3):** decreases allowed, down to −10% (`premium_change_min`, the range that ran
before; config said −20% but the code never used it), headroom 5 points.

**Result on Oracle: no segment takes a decrease, in any case or book.** Prices and profit are identical to the run
before (258 rows, checked with the switch on and off). The 3 motor segments and all FGA/Marine segments under target
lose profit at every decrease (motor −1%: −0.1K to −7.6K; −5%: −0.5K to −38K) because customers react little to price
(arc elasticity about −0.5 at the measured renewal): a cut gives away more premium than the extra customers bring. A
test run with very price-sensitive customers (k = 80, not kept) chose Grow for 3 motor and 62 other-line segments, all
under 95% and all more profitable, so the rule works when the price reaction supports it. Grow becomes live only if the
manager's price sensitivity (A2, `no-quote-logs`) or real quote data shows stronger reactions.

**Not backtested:** the rule changes no price on Oracle today, so there is nothing for the gate to compare; it must pass
the gate the first time it moves a price.
*Test case (2026-12-10): `tests/grow_backtest.py`.* It forces Grow on the Oracle results by making customers
price-sensitive (the "high" case's k = 80, test only), in a scratch folder (`data/trial_grow`; real results untouched,
checked). It reruns step 09 and the gate (step 13) with Grow on, checks every decrease against the rules
(`tests/grow_checks.py`), then reruns step 09 with Grow off as a control. **First run: 21 of 21 checks pass.**
- **Gate:** 183 of 183.
- **Decreases:** 66 segments take one (FGA 51, Marine 12, Motor 3). Every one comes from the Grow rule, stays inside
  −10%, was at least 5 points under target at no change, stays under target, keeps the retention floor and earns more
  than no change.
- **Segment rules:** each of the 27 credible segments takes its most profitable allowed decrease, and no credible
  segment holds when one exists. The 39 small segments that borrow their group's decrease each earn it on their own
  figures.
- **Decrease check:** it agrees per book ("worth it now", same count).
- **Control (Grow off):** no price below 0. Only the 66 Grow segments move, and they gain 17.53M profit at that price
  reaction.
- **The test can fail:** run against a stricter headroom, target or minimum, the checks flag the decreases.

Run it again when the manager sets the price reaction or the decrease limits, and before Grow moves a real price:
`.venv/Scripts/python.exe tests/grow_backtest.py` (about 3 minutes; `--k-high` sets the price reaction). The same rules
check any run: `.venv/Scripts/python.exe tests/grow_checks.py data/real/02_facts`.

**Decrease check (2026-12-07): is Grow worth offering this company?** Step 09 now answers it from the company's own
data, per book, in `fact_decrease_verdict.csv` (one row per segment in `fact_decrease_check.csv`). For each credible
segment it searches for the smallest price reaction **k** at which:

- *grow*: a decrease (down to `premium_change_min`) earns more than no change and stays under target (segments at
  least `decrease_headroom` under target only);
- *target*: a decrease brings a segment that is over target down to the target. This is only possible if the customers a
  cut brings are cheaper risks (`risk_gamma`); more customers of the same risk never lower the combined ratio.

It also gives, at the deepest decrease, the extra customers needed against those the strongest case gives, and the
fall in claims per customer needed against the one given. Verdict per book: **worth it now** (a sensitivity case
already picks a decrease), **worth testing** (it would at k up to `[pricing] decrease_check_max_k`, demo default 16 =
twice "high"), **not worth it** (needs more than that, or no segment is well under target). The mix of new customers
is the model's assumption, not measured: there is no per-policy new/renewal flag with actual claims yet.

On Oracle: **FGA worth testing** (pays from k = 11.08; cases 3 / 5 / 8), **Motor not worth it** (k = 25.20 for
Northern Private TP at 59.4%, 50.15 for Southern Private TP; the 13 over-target segments can never reach target by a
cut: the closest needs claims per customer 13.81% lower, the model gives 0.79%), **Marine not worth it** (k = 35.60).
Check against the optimizer: with "high" set to k = 80 (test only) the check named exactly the 27 segments the
optimizer chose Grow for. Prices and profit are unchanged.
*Loaded in Power BI 2026-12-10* (Desktop, blank queries through `DataFile`, M kept in `powerbi/queries/`):
`fact_decrease_check` (40 rows) and `fact_decrease_verdict` (3 rows), no relationships yet; "inf" (no price reaction
is enough) loads as blank. Current run, after the 12-09 forecast change: **FGA worth testing from k = 10.30**, Motor
not worth it (k = 25.15), Marine not worth it (k = 26.12). No visual reads them yet.

**Measured: new vs renewing customers (2026-12-07, `tools/new_vs_renewal_lr.py` -> `fact_new_vs_renewal_lr.csv`).**
Motor policies 2020-2025 split by chassis (renewal = every car insured with us just before, step 17's -30/+60 day
window; 2019 left out, no earlier history): 2.46M new, 0.36M renewal policies, actual incurred over written premium.
New customers' loss ratio is **4.3% higher** than renewers' (82.4% against 79.1%, 95% interval +1.6% to +6.8%):
slightly fewer claims (0.099 against 0.103 per car-year) but dearer ones (6,043 against 5,465 SAR), for about the same
price (726 against 715 SAR per car-year). It changes by year (cheaper in 2022-23, dearer in 2020 and 2024). No segment
with enough claims shows new customers clearly cheaper; three small commercial segments show them clearly dearer.
**So the data does not support cheaper risks joining after a cut**: a decrease cannot bring an over-target motor
segment to target (it would need 13.81% cheaper customers), and `risk_gamma` = 0.5 (cheaper risks react more) leans,
if anything, the wrong way. Not changed: `risk_gamma` is a manager setting (A2); this is the evidence for that talk.
Limits: claims are per policy, so fleets with new and renewed cars (988 policies) are left apart; 2024 is the least
developed year.

## 6i. From the manager's delivery plan (2026-12-08)

Items from the manager's "PredictDSS Enhancement Plan" (Plan tab, underwriting section UW-00 to UW-43) that this plan
did not have. The manager's "Ref." codes use an older numbering and do not match the codes in this plan; the
**Mgr** column gives the manager's UW number.

| # | Item | Mgr | Pri |
|---|---|---|---|
| P1-26 | **Retention, renewals and new business: fix and review.** (a) Find why "Policies kept" on What-If and Safe Zone drops to about 14% of policies at a 0% price change while "Customers kept" stays at 100% (counted table, grain, filters). (b) Rebuild the retention measures from one base measure, [Policies in force] (distinct policy count), with [Policies kept] and [Customers kept] built from it with the same date logic; at 0% both are within 1% of 100% and match a SQL count. (c) Review the logic of renewals, new business and retention end to end (pipeline and Power BI) and rate it ready for production or not, with what is left. (d) A short doc explaining the logic of each (renewal, new business, retention): definition, source, calculation, where it shows | UW-01, UW-03 | P1 |
| P1-27 | **Outlook page, the first page of the report.** A new opening page with only the few most important figures, leading into the Forecast page | UW-12 | P1 |
| P1-28 | **"Buffer to break-even": one sign everywhere.** Positive = room before a loss, negative = already past break-even; renamed "Room before break-even (pts)". Same sign and label on every card and chart on Safe Zone and What-If. **Done in the model 2026-12-10** (Desktop, `DSS prediction.pbix`): Safe Zone card row "Room before break-even (pts)" shows signed values (+5.52 today, -4.64 at 104.64%), its break-even rule shows the same number; the row is added to What-If (next-year plan and replay last year), Change = Scenario minus the comparison column, green when room grows. The Deneb map has no room number, only the break-even edge | UW-05 | P1 |
| P1-29 | **Service vs server check.** Refresh the service and Report Server reports on the same day and compare the regression page plus five headline figures per page; no difference | UW-17 | P1 |
| P1-30 | **Release routine.** Each release: add the new measures to the regression page, run it, save a numbered `.pbix` (e.g. `PredictDSS_UW_v1.2.pbix`), publish to the server and update the register (R1.2 after the data and page items, R1.3 after forecast, IBNR, control and action items) | UW-29, UW-43 | P1 |
| P1-31 | **UW Control & Action Log page.** Referrals, authority breaches, quote-to-bind, turnaround and rate achieved vs plan; open actions overdue first; realised vs expected impact; link to the APEX action form | UW-42 | P1 |
| P2-13 | **Theme and navigation.** Neutral colour for the active tab; status shown with icons plus blue / orange colours (readable in grayscale); What-If button in the tab bar on every page; theme JSON saved for reuse | UW-10 | P2 |
| P2-14 | **Line → sub-line / product hierarchy** on the profitability page, with a field parameter so the split dimension can be changed. **If applicable** to the data | UW-24 | P2 |
| P2-15 | **Study, then decide:** forecast new-business policy count by month (trend and seasonality) and use it to spread fixed expenses in the break-even calculation. Check whether it applies (admin is a rate of premium today, not a fixed amount) | UW-35 | P2 |
| P2-16 | **Study, then decide:** forecast premium and claims by line and by office, with range band, scaled to the company total, small offices grouped as "Other". Check whether it applies (office data and credibility) | UW-37 | P2 |
| P2-17 | **UW control view.** Profile the policy and quotation tables for referral, approver, authority limit, quote date and bind date; build a control view (referrals, authority breaches, quote-to-bind, turnaround) from the fields that exist; list the missing fields | UW-39 | P2 |
| P3-4 | **Security by role and line.** Folder permissions by AD group (DSS_UW_Users, DSS_CEO, DSS_Admin) and row-level security roles on the server; DSS_USER_LINE (user, line) with an APEX admin page and a Power BI role filtering lines by USERPRINCIPALNAME() (a line underwriter sees only their lines, a manager sees all) | UW-16, UW-41 | P3 (phase 4) |
| P3-5 | **Renewal view and Renewal Pipeline page.** Policies expiring in 0–30, 31–60 and 61–90 days with last year's premium, claims, loss ratio and claim count (renewed and cancelled left out); a page with the buckets and a policy table with a suggested action (renew, reprice, refer, decline) from configured rules and the rule that fired. Could be part of Path to Profitability | UW-22, UW-25 | P3 (phase 4) |

## 7. Order of work

**Phase 1 (P1, about 4–5 weeks):** the page fixes first because they are quick and visible, then the two big builds.

1. Week 1, quick wins (S/M): P1-1, P1-2, P1-6, P1-15, P1-14, P1-22, P1-23, page order (section 3).
2. Week 1–2: P1-8 (new matrix), P1-19 (result per SAR 100), P1-7, P1-3 (detail tab), P1-13 (two slider sections).
3. Week 2–4: **P1-12 mid-year as-of** (pipeline + gate + tested on a June 2024 cut), then P1-4.
4. Week 3–5: **P1-17 saved scenarios** (APEX table or the demo fallback), then P1-16, P1-18.
5. Week 1–2: **P1-25 commission setting** (section 6g): Power BI follows the pipeline's setting, page 2 deducts commission,
   then both settings run on Oracle and pass the checks. Before P1-19, because "per SAR 100" depends on it.
6. Week 4–5: P1-9 (decreases), P1-10 / P1-21 (renewal / new business split), P1-11 (after the manager confirms), P1-20 layout.
7. In parallel: the manager review (G4) and the DBA questions, so P1-11 and P2-4 are not blocked.
8. P1-24 client data handling: interim safeguards in week 1; the read/write module and the database backend over
   weeks 2–5, before any other company's data is extracted. The client checklist (section 5a) goes to each new client
   at the first meeting.

**Phase 2 (P2):** print pack, scenario compare, budget vs forecast, summary text, large claims switch, new-business
settings, net of reinsurance, forecast vs actual tracker.

**Phase 3 (P3):** live data through APEX, a price inside each segment, IFRS 17 view, the other lines' DBA fixes.

**Phase 4 (P3, from the manager's delivery plan, section 6i):** security by role and line (P3-4), renewal view and
Renewal Pipeline page, possibly inside Path to Profitability (P3-5).

Section 6i's P1 items join phase 1 (P1-26 retention review first, then P1-27 Outlook page, P1-28, P1-29, P1-30, P1-31)
and its P2 items join phase 2 (P2-14 if applicable; P2-15 and P2-16 are studies before any build).

Every model change keeps v1's rule: it is tested on the made-up companies and must pass the backtest gate on Oracle
before it replaces what runs now.

## 8. Questions for the manager (one meeting)

1. Claim cost: **estimate − recovery** (paid + outstanding − recovery)? Or something else? (P1-11)
2. Replay last year: claims fully fixed (A), or lost customers take their claims with them (B)? (P1-14)
3. Decreases: allowed for segments under target, and down to how much (−5%, −10%, −20%)? (P1-9)
4. The real admin expense rate per line, or who in finance has it? (P2-4)
5. Is a mid-year cut-off at the end of a month enough (e.g. 30 June), or any day? (P1-12)
6. The decision pack rows A1–A4 (target, price reaction, floors, renewal window). (G4)
7. Commission and admin (answered 2026-11-26, section 6g): each all in or all out, admin by the same rule; company
   settings, no live page switch. (P1-25)

## 6c. Full premium on every page (2026-11-25, provisional until the manager answers)

*Superseded by section 6g: the manager answered on 2026-11-26. Page 2's result without commission (below) is no longer allowed
when the premium includes commission.*

- Premium is the **full premium, before commission**, on every page. Loss ratio = claims / that same premium.
  Page 2 and Forecast agree: 422.8M premium, 422.2M claims, 99.9%, for every line.
- Page 2's result = full premium - claims, before commission and admin (user, 2026-11-25): +0.56M. Commission (26.53M) is shown on the detail card, not deducted. Pricing pages still deduct commission and admin.
- The premium-after-commission trial (`data/trial_net`) was not made live. The code stays, off by default
  (`[business] premium_basis = "before_commission"`).
- **Open:** the pricing pages (Optimal Price, What-If, Safe Zone) use the same full premium but another total:
  427.1M and 96.5% loss ratio against 422.8M and 99.9%. The gap is mostly FGA claims (31.2M in the pricing book, 48.0M on
  Forecast). It needs step 09's no-change book scaled to each line's Forecast total, tested and through the gate.
  *Done 2026-12-09 (section 6b): `nochange_basis = "forecast"`.*

## 6d. One number format (user rule, 2026-11-25)

Every percent, point, factor and short amount (M/K/B) has two decimals on every page, in cards, tooltips, Deneb visuals and alert texts.
Full riyal amounts, counts and years stay whole; chart axis ticks may be whole; claim frequency keeps three decimals (0.05 would hide differences).

## 6e. Page 2 status (user checklist, 2026-11-25; file saved 13:47)

Confirmed in the saved file: matrix and segment label specs current, three cards (Exp Result, Exp Premium, Exp Claims), old margin and loss-ratio tables removed.
User reports the label click and drill-through work. Open: claims card and matrix titles, region chart label decimals, 2b (2a dropped by the user, 2026-11-25), final claims tooltip,
result per SAR 100, renewals / new business slicer; later P2-6 and 6a. Waiting: manager (premium basis, recoveries), finance (admin), P1-12.

## 6f. Claims drivers page, 2b (2026-11-26)

Design: `docs/mockups/page2b_claims_drivers_v2.html`. Measures (folder 14 Claims Drivers) and the slicer table `CD Large Claims` are built by
`powerbi/claims_drivers/build_measures.py` + `apply.ps1`. Current year = paid + outstanding + still to come; forecast = premium x claims per 1M premium
x cost per claim (an explanation of the forecast, not how the model computes it). Without large claims = the part above each claim's limit taken off
(2024) and the forecast's large-claim load (2025); the claim count does not change. Checks: totals equal page 2 and the Forecast page; zones add up.
Known limits: motor classes share one motor claim-count forecast (same % change); non-motor counts are thin (Fire 85 -> 213).

**Manager formula for claims (2026-11-26).** Total Claims Amount = Paid + Outstanding + IBNR - Recovery. IBNR keeps the reserving
estimate (step 14; the manager's "IBNR rate x paid" is not used, user's choice). So far only the Claims drivers current-year card deducts
recovery (2024: 477.65M - 3.85M = 473.80M); every other figure, the forecast and prices are still before recovery. Deducting it everywhere is
P1-11: a pipeline change (reserving, forecast, pricing) through the backtest gate.

## 6g. Commission and admin: all in or all out (manager, 2026-11-26) — P1-25

**The rule.** The company chooses whether its dashboard includes commission. If it does, every calculation in the model
and on every page includes commission. If it doesn't, none of them does. No page, card, tooltip, price or alert may mix
the two. This replaces sections 6b ("Expenses on page 2") and 6c.

| | With commission | Without commission |
|---|---|---|
| Premium | Full premium, before commission (`VUW_TOTAL_PREM`) | Premium after commission, on every policy, from steps 01 and 20 onward |
| Commission | Deducted as an expense in every result, ratio, price, optimizer run and alert | Never deducted again and never shown (no card row, no What-If commission slider) |
| Loss ratio | Claims / full premium | Claims / premium after commission |
| Page 2 result | Premium - claims - commission (today it leaves commission out: must change) | Premium after commission - claims |
| Setting | `[business] premium_basis = "before_commission"` | `premium_basis = "after_commission"` |

**Demo default:** with commission (the current setting, and what finance reports). On 2026-11-25 figures page 2's result
moves from +0.56M to about -25.97M (0.56M - 26.53M commission). The user resets it with the manager.

**Admin follows the same rule (manager, 2026-11-26).** A second setting, `[business] include_admin` (true / false), all in
or all out like commission. With admin: the assumed admin (`admin_expense_rate`, 10% of the full premium) is deducted in
every result, ratio, price, optimizer run and alert, page 2 included (today page 2 leaves it out: must change). Without
admin: it is deducted nowhere and shown nowhere, prices included. Unlike commission, admin is not in the premium, so
switching it off **does** change profit and the recommended prices. Demo default: with admin (prices and alerts already
include it). On 2026-11-25 figures page 2's result with commission and admin is about -68.3M.

**Where it is set.** Company settings, like the target: `config.toml` now, an APEX screen later. The pipeline runs once on
them. **No live page switch** (manager, 2026-11-26): changing a setting means a new pipeline run.

**How Power BI follows the setting (user question, 2026-11-26).** Order: the user saves the setting in APEX → the
pipeline runs on it → Power BI refreshes. The pipeline writes two things to the report table: the setting it **ran
on** and the time. Power BI reads only that, never the APEX value directly, so pages and numbers always match one run.
If APEX holds a newer value than the last run, every page shows "Settings changed, figures update after the next run".

| What | Follows the setting? | How |
|---|---|---|
| Calculations | Yes | Every measure reads the setting once (one helper measure each: `Incl Commission`, `Incl Admin`). Prices, optimizer and alerts come already computed by the pipeline |
| Text (titles, subtitles, tooltips, alert wording, "how is this calculated") | Yes | Titles and subtitles use fx (a text measure); tooltips and Deneb text read the same measure; the paginated reports use expressions |
| Names of fields in tables and matrices | No, fixed in the file | Neutral names ("Premium", "Expenses", "Result") with the basis stated in the subtitle ("Premium before commission"). Row labels inside a matrix can change, because they are data |
| Layout (moving or adding visuals) | No | Built so nothing leaves a gap: commission and admin are rows in a matrix or bars in a Deneb visual, which drop out when blank; a card that only means something "with" turns blank and transparent. Deneb visuals (bridge, per SAR 100) redraw fully. The What-If commission slider stays but shows "not used". The paginated print pack and Management Alerts can hide whole sections |

**One check that proves it.** With admin held the same, the profit or loss in SAR must be the same in both commission settings: a riyal of commission leaves
either from the premium or as an expense. Only premium, ratios and "per SAR 100" may change. For this to hold, the admin
expense and the risk and target margins must stay rates of the **full** premium in both settings (today they are taken on
whatever premium the run uses, so "without" would show less admin and different prices). Default: keep them on the full
premium, so the switch changes how the numbers read, never the recommended prices.

**What exists.**
- Pipeline: steps 01, 05, 06, 09, 10, 13, 15, 20, 21 follow `premium_basis` (`settings.commission_expense`). The
  "without" setting has only been tried once (`data/trial_net`), never run end to end or through the gate.
- Power BI: does not know the setting. About 64 references to commission in `measures table.tmdl`, plus the Deneb specs
  (`segment_grid`, `safe_zone_map`, `what_if_bridge`, `exp_detail_card.dax`), the What-If commission slider
  (`WI Commission Change`) and `Management Alerts.rdl`.

**Every output follows the settings: shown when "with", gone when "without" (user, 2026-11-30).** Not only the Power BI
pages: anything that shows commission or admin follows the same rule. If the company wants commission, it shows in Power BI
and everywhere else; if not, it disappears (no row, bar, card, slider, label, tooltip line or sentence left behind, and no
empty gap). Admin the same, with its own setting. This covers:
- Power BI: every measure, card, matrix row, chart bar, tooltip, title / subtitle, the What-If sliders and the Deneb specs
  (`segment_grid`, `safe_zone_map`, `what_if_bridge`, `lever_panel`, the tooltips, `exp_detail_card.dax`).
- Paginated reports: the print pack and `Management Alerts.rdl`.
- HTML the pipeline writes: the alert email (`16_email_alerts.py` → `alert_email_preview.html`) and any later HTML report.
- Mockups and checklists used to design or check pages (`docs/mockups/page2_*.html`, `page4_what_if*.html`,
  `docs/PAGE2_CHECKLIST.html`): updated or marked "with commission and admin" so a page is never built from a mockup that
  ignores the setting.
- Any new page, visual or HTML from now on: built with the setting from the start (part of its done check).

**Tasks.**
1. Pipeline: admin and margins on the full premium in both settings (steps 05, 09, 15, 21); check steps 04, 07, 11, 14,
   17, 25, 26 read the premium of the chosen setting and never deduct commission themselves.
   Add `include_admin`: when false, steps 05, 09, 11, 15, 21 deduct no admin (and the technical premium has no admin load).
2. Pipeline writes both settings to the report table (`dim_report_window.PREMIUM_BASIS`, `INCLUDE_ADMIN`), so Power BI
   reads them, not a guess.
3. Power BI: page 2 result deducts commission and admin when their settings are "with"; admin rows and the admin
   bar hide when "without", the same way as commission. Every measure that uses commission reads
   the setting; commission rows, the commission slider and the "commission" bar in "per SAR 100" (P1-19) hide when "without".
   Each page's subtitle says "Premium before commission" or "Premium after commission".
4. Print pack, Management Alerts and the alert email (HTML): the same wording and figures; commission and admin lines drop
   out when "without". Mockups and checklists marked or updated (list above).
5. Run the settings on Oracle (with / without commission, with admin; then without admin). Checks: result in SAR equal
   across the two commission settings (to 0.01M) on every page; no admin anywhere when it is off; page 2 = Forecast = pricing
   pages within each setting; backtest gate passes in both.

## 6h. From the report documentation review (2026-12-07)

Found while writing the report documentation (Claude Doc "DSS Prediction Report — Documentation"). Check that each item is
not needed before removing it.

- **Unused model tables:** remove `fact_alerts`, `fact_line_experience`, `fact_line_quality`, `fact_model_performance`,
  `fact_profitability_surface`, `dim_zone`, `ActionLevers`, `chart`, `Language`, `MR Error Rows`, `RecBridge`,
  `Premium Change`, `Claim Cost Change` (no visual uses them).
  *Checked 2026-12-09* (report layout, DAX dependencies, relationships in `DSS prediction.pbix`): **keep `dim_zone`**,
  claims get their zone through it (`fact_claim` → `dim_zone` → `dim_zone_summary`). The other 12 are safe to remove
  after deleting what reads them, none of it used: measures `AR Smart Waterfall Bars`, `Line Premium Extracted`,
  `Line Premium Left Out`, `Line Claims Match Rate`, `Line Year Loss Ratio`, `MR Error 3/6/12 Months`, and the
  Forecast horizon slicer's leftover visual filter on `fact_model_performance` ("not Next 2 weeks"). Delete in Desktop.
- **Older Safe Zone sliders:** remove the slicers and their tables (`Premium Change %`, `Claim frequency change`,
  `Claim severity change`, `Exposure growth`, `Expense change`) if not needed.
  *Checked 2026-12-09:* the 5 slicers are hidden on Safe Zone; the tables have no measures or relationships and nothing
  reads them. Safe to remove.
- **Done 2026-12-10** (both items above, in Desktop, `Desktop\DSS prediction.pbix`; before-copy in
  `data/real/backups/unused_tables_2026-12-10`): 17 tables removed (87 → 70), `dim_zone` kept; the 8 measures, the
  Forecast slicer's filter, the 5 hidden Safe Zone slicers and the `fact_alerts` / "Errors in fact_alerts" queries removed.
  No measure in error; Forecast and Safe Zone figures unchanged; the Forecast filter-panel bookmarks still work. Left as
  they were: stale filter entries inside some bookmarks (the 3 Forecast filter bookmarks now also hold the old
  `fact_model_performance` filter, ignored by Power BI, next to older ones for `Annual Growth Rate`, `WaterfallSteps`,
  `Target Combined Ratio`) and two old "Errors in fact_claim" queries. Not yet published to Report Server.
- **Unused measures:** review and remove the 107 of 520 measures that no visual uses.
  *Done 2026-12-10:* 115 of 534 were unused (not on any page, tooltip, filter, conditional format or bookmark, and
  not feeding a used measure; nothing in the pipeline or paginated reports reads them). 102 deleted (534 → 432), no
  measure in error, every measure on a page still present. Kept on purpose: `Rec Action` (P1-9 visual to come) and
  the 12 P1-26 retention measures (`docs/RETENTION_RENEWALS_NEW_BUSINESS.md`). Before-copy and measure list in
  `data/real/backups/unused_measures_2026-12-10`; `docs/report_documentation/build/explain.py` updated.
- **Company actions for Path to Profitability (APEX):** the company enters its own actions and sizes in APEX, replacing
  the fixed levers. Not built.
- **Underwriter worklist (APEX):** planned in APEX. Not built.
