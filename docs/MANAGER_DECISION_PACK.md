# Manager decision pack (draft, 2026-11-17)

Every choice the prototype made on the business's behalf, in one place, so the manager can approve, change or reject
each one. Nothing here is final until it is answered in writing (email or Teams) and recorded in `docs/HANDOVER.md` §9
with the date and who decided (plan item G4; `docs/TASK_PLAN.md` Task 1 holds the background).

Figures: the Oracle run of 2026-11-16 (motor data ends 2025-01-20), unless a row gives another date. "Next year" is the
optimizer's book: renewals plus next year's new business.

**Where it stands today.** Motor 2024: written premium 358.9M, combined ratio 112.0% against a target of 95%.
All lines: 401.0M, 105.7%. Doing nothing next year, motor would lose about 75.4M (CR 121.2%). The recommended prices
(+11.9% on average) cut the loss to 26.3M (CR 106.9%), because the retention floors stop 18 of 22 motor
segments short of the target. The other lines are under target and their prices are held.

## Demo defaults (2026-11-17, provisional)

Taken by Claude at the user's request so the demo runs on one stated set of rules. **None is a manager decision:**
each is reset with the manager row by row (the sections below give the options). The rule used: keep what the demo
already runs unless it cannot stand even for a demo; nothing was changed in the code or settings to take them.

| # | Demo default | Why |
|---|---|---|
| A1 | 95% combined ratio, every line | One target everywhere; the data-derived default needs the manager's parameters |
| A2 | Slope 3 / 5 / 8, the report leads with **base (5)**; low and high always shown | The middle of an unmeasurable range; the range stays visible |
| A3 | Floors on renewers: 89% segment, 94% portfolio | Same strictness as the original 80% / 85% |
| A4 | Renewal window −30 / +60 days; new business reacts to price like the segment's renewers | Measured from the data; no data to say new business reacts differently |
| A5 | Expected claims from experience × trend; smallest increase reaching the target | Already the demo's method (`docs/PAGE_RECONCILIATION.md` §9) |
| A6 | Admin 10%, risk margin 5%, target margin 5%, every line | No per-line rates given |
| A7 | Gender and nationality **off** | The safe side until the manager and regulation say otherwise |
| A8 | One price per segment | H5 needs H4 and the manager first |
| A9 | The **GLM** shares each segment's claims between its policies; LightGBM stays a reported challenger | Its gain is small and it has no relativity table to show or file |
| B1 | **Written year** (2024 = 358.9M); the report keeps its "Needs finance manager approval" flag | Every page adds up on it; the flag stays because finance must still approve |
| B2 | Bornhuetter-Ferguson as built | Best tested option; the 2023 break is the actuary's call |
| B3 | Claims **gross** of recoveries; nothing relies on close status | The data has no reliable recoveries split or close dates |
| B4 | Cut-off from the data; maturity 99% earned / 98% paid | As built (`docs/DATA_CUTOFF.md`) |
| C1 | Three terms (Actual, Estimate, Forecast); 2024 stays on the Actual line, marked Estimate in the tooltip | As built |
| C2 | P10–P90 of past misses, as shown | Honest; narrowing it would hide real error |
| C3 | Premium-needed line **not shown** | Not asked for yet |
| D1 | **Gross** of reinsurance | Premium and claims are both gross, so consistent |
| D2 | No benchmark, no trend, motor's price reaction | None given; FGA and Marine prices are held anyway (under target) |
| D3 | Motor's lever sizes and wording; high-cost claim from motor's share | No per-department values given (known wording issue: "Mandatory garage list" on Fire) |
| D4 | The bridge starts the other lines from the expected-claims book | It is the only start at which the steps add up |
| D5 | Medical loaded without claims (blank, not priced) | No claims source yet |
| E1 | No alerts email recipients (nothing is sent) | Recipients are the manager's to name |
| E2 | Motor Private, Commercial, Rent a Car; Motor Trade and Rukhsa shown but without recent business | As in the data |

---

## A. Prices: these change the recommended price directly

| # | Decision | In the demo now | Effect | Options / question |
|---|---|---|---|---|
| A1 | **Target combined ratio** (TASK_PLAN 1) | One target, **95%**, for levers, optimizer, alerts and the report, and for every line | Sets every price. At 95% only 7 of 22 motor segments reach it | Keep 95%; set it from the data (last 5 profitable mature years, `docs/TARGET_CR.md`); or a target per line (FGA and Marine use motor's today) |
| A2 | **How strongly customers react to price** (E2, E3) | No quote logs exist, so this is an assumption: slope 3 / **5** / 8 (low / base / high), held at the strength it had at an assumed 90% renewal | Base +11.9%, result −26.3M. Low +20.9%, **+4.6M** (CR 98.9%). High +7.9%, −41.2M (CR 111.4%). This is the largest single driver of the price | Approve the range and which case the report leads with. It is shown as a range everywhere because it cannot be measured |
| A3 | **Retention floors** (E4, TASK_PLAN 13) | Floors on renewers: a price must keep **89%** of a segment's no-change renewers and **94%** of the portfolio's (the old 80% / 85% strictness, rebased) | They hold 18 of 22 motor segments below target (16 by the segment floor, 2 by the portfolio's). Looser floors mean higher prices, more profit and fewer customers | Keep; set new floors on the measured renewal rate; or compare in `fact_floor_sensitivity` (89 / 91 / 94 / 96%) |
| A4 | **Measured renewal** (E1, TASK_PLAN 13) | The same car (motor) or the same client (other lines) insured again from 30 days before expiry to 60 days after. Motor **14.3%** (segments 10.7–51.8%), FGA 12.1%, Marine 1.3%. Replaces an assumed 90% | Only 17.5% of motor's next-year premium is renewals; the rest is new business. That is why the floors bite | Confirm the −30 / +60 day window. Confirm that new business reacts to price like the segment's renewers (an assumption) |
| A5 | **Expected claims and the price rule** (TASK_PLAN 9) | Expected claims = reliable results × a bias-corrected trend (**1.094**). The price is the smallest increase that reaches the target within the floors | Reversing to the model's claims and "most profit" changes every price and the alerts | Approve; or `expected_claims = "model"` and `selection_rule = "max_profit"` |
| A6 | **Expense loadings** (TASK_PLAN Task 1) | Admin 10% of premium, risk margin 5%, target margin 5%; the same for every line | Each point of expense is about a point on every combined ratio | Confirm, or give the rates per line |
| A7 | **Gender and nationality** (TASK_PLAN 7) | Not used (`use_gender` / `use_nationality` = false) | None today | Allowed or not, per factor (regulation, fairness) |
| A8 | **A price inside each segment** (H5) | One price change per zone × class × policy type | — | Later: only if the GLM proves it ranks risk better (H2, H4) |
| A9 | **GLM or gradient boosting inside each segment** (H4) | The GLM (relativities at strength 0.6) shares each segment's expected claims between its policies; segment levels come from experience either way | LightGBM fits each policy's claims better on all 6 test periods (deviance 0.9950 vs 0.9964 against car-years alone; a small gain), ranks about the same (Gini 0.161 vs 0.160). Segment prices would not change | Keep the GLM (a relativity table per factor, easy to explain and file); or LightGBM (a little more accurate, explained by charts not a table); or both, LightGBM as a check |

## B. The figures every page shows

| # | Decision | In the demo now | Effect | Options / question |
|---|---|---|---|---|
| B1 | **Reporting basis** (TASK_PLAN 8) — *finance manager* | Policies **written** in the year, their whole premium: 2024 = 358.9M. Alerts judge the same policies only inside the year (172.5M) | Finance reports 505.0M **earned** in calendar 2024, so the dashboard differs on purpose | Approve; or `year_basis = "calendar"` and rerun steps 5, 6, 7, 11, 12 |
| B2 | **Claims still to come** (TASK_PLAN 6, H12) — *actuary* | Bornhuetter-Ferguson on every policy year (expected loss ratio over 3 years, 87.2%) | 2024 CR 103.2% → **112.0%**. It lagged the 2023 fall (Direct → Broker), so 2024 claims are probably 3–9M (1–2%) high | Keep; a shorter expected-loss-ratio window; the company's own reserving factors; or an actuary's view of the 2023 break |
| B3 | **Recoveries and claim dates** (TASK_PLAN 11) — *with the DBA* | Recoveries not deducted (2021–23 later recovered 4–6%). No report dates, almost no close dates | Claims shown gross of recoveries; reporting delay cannot be measured per claim | Before or after recoveries? Can the warehouse supply report and close dates? |
| B4 | **Data cut-off and maturity** (TASK_PLAN 5) | Cut-off from the data; maturity 99% earned and 98% paid; stale warning after one cycle + 1 month | Decides which years count as reliable | Confirm (actuary for the maturity levels) |

## C. How the Forecast page presents uncertainty

| # | Decision | In the demo now | Effect | Options / question |
|---|---|---|---|---|
| C1 | **A year still running on the chart** (TASK_PLAN 10) | Motor's 2024 claims are mostly estimate (recorded 159.5M, shown 348.7M: 189.2M still to come) but sit on the Actual line; the tooltip marks them Estimate | Readers may take an estimate as actual | Keep the three terms (Actual, Estimate, Forecast), or move 2024 to the Forecast line? |
| C2 | **Range on the forecast cards** (TASK_PLAN 12) | P10–P90 of how far past 12-month forecasts missed, around each card's figure: loss ratio 75.4%–163.6% (forecast 97.7%), premium 300M–647M (forecast 390.4M), underwriting −154M to +95M | Honest but very wide, and wider than on 2026-11-05 (74–129%); few past origins (2022–23), so the limits are rough | Accept; a narrower interval; fewer years; or correct the past bias in the forecast |
| C3 | **Premium-needed line** (plan §1) | Not shown | — | Should the Premium tab show the premium needed to reach the target? |

## D. The other lines (FGA, Marine, Medical)

| # | Decision | In the demo now | Effect | Options / question |
|---|---|---|---|---|
| D1 | **Gross or net of reinsurance** (F1, F2) | Gross premium and claims (consistent). The company keeps about 14% of Fire | Gross indications: FGA −51% to −63%, Marine −4% to −7%, all low confidence. On net figures they could differ a lot | Price on gross or net? If net, the reinsurance data is needed |
| D2 | **Benchmark loss ratios, trend and price reaction** (F5) | No benchmark (each department is its own complement), no trend, motor's price reaction | FGA (CR 43.6%) and Marine (90.1%) stay under target, so prices are held | Give a benchmark loss ratio per department, a trend and a price reaction, or approve "none" |
| D3 | **Levers on Path to Profitability, UW Controls, Bonus-Malus** (F6) | Motor's lever sizes and action wording ("Mandatory garage list" shows for Fire). High-cost claim: from motor's share (FGA 7,634, Marine 34,569) | The pages show the other lines with motor's playbook | Lever sizes and the high-cost claim size per department (`[lines] levers`, `[lines] high_severity_claim`), and their own action wording |
| D4 | **What-If bridge start for the other lines** (F6) | Starts from the optimizer's no-change book (expected claims), not the year's actual result | Marine Cargo starts at +0.70M on the bridge but −1.60M on the Today card | Accept with a note on the page, or show both |
| D5 | **Medical** (F3) — *with the DBA* | Loaded with no claims; blank on the claim pages, not priced | — | Where are the medical claims? |

## E. Running it

| # | Decision | In the demo now | Options / question |
|---|---|---|---|
| E1 | **Alerts email** | Recipients and schedule come from the settings tables | Who receives it, how often, and when |
| E2 | **Motor classes** | Motor Private, Commercial, Rent a Car priced; Motor Trade and Rukhsa have no current-year data | Confirm the list |

---

**How to answer:** a written yes, or the new value, per row. For each answer, the setting and the steps to rerun are
named in `config.toml` beside the setting (marked `[MANAGER DECISION]` or `[PROVISIONAL]`). The most urgent rows are
A1–A4: together they decide whether next year's motor book, at the recommended prices, makes a small profit (+4.6M
in the low-reaction case) or still loses 26–41M.
