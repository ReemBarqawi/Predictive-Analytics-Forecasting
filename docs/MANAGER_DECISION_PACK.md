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
| A10 | Path levers **stack** in plan order (each acts on the cost the earlier ones leave), then one cap stops the plan at the target | Repricing and bonus-malus act on the same policies, so adding their points overstated the plan |
| A11 | The price model stays the **GLM in use**; the improved model (today's premium as a factor) is tested and kept ready, not used | Its gain is real but changes only 2 of 66 segment decisions today, and it needs this row's decision first |
| A12 | A rating-factor level needs **30 claims** for its own factor (else it prices like the most common level) | Mainly a protection; today it touches only the Northern zone (about 27 claims in 2022-2024) |
| A13 | Mid-year: prices are for the **next calendar year**; the book priced is the 12 months written to the as-of date | Budgets and the pages are by calendar year |
| B1 | **Written year** (2024 = 358.9M); the report keeps its "Needs finance manager approval" flag | Every page adds up on it; the flag stays because finance must still approve |
| B2 | Bornhuetter-Ferguson as built | Best tested option; the 2023 break is the actuary's call |
| B3 | Claims **gross** of recoveries; nothing relies on close status | The data has no reliable recoveries split or close dates |
| B4 | Cut-off from the data; maturity 99% earned / 98% paid | As built (`docs/DATA_CUTOFF.md`) |
| B5 | **With commission and with admin**: full premium, both deducted everywhere, page 2 included | Manager's rule 2026-11-26 (each all in or all out, company settings, no live switch); "with" matches what finance reports and today's prices. Power BI not yet aligned (P1-25) |
| B6 | Policies charged under SAR 200 a car-year stay in motor as they are | Waiting for underwriting to say what they are |
| C1 | Three terms (Actual, Estimate, Forecast); 2024 stays on the Actual line, marked Estimate in the tooltip | As built |
| C2 | P10–P90 of past misses, as shown | Honest; narrowing it would hide real error |
| C3 | Premium-needed line **not shown** | Not asked for yet |
| C8 | Pages stay on **full-year 2024** (`[report] as_of_date = 2024-12-31`) until a newer extract | The extract ends 20 Jan 2025: on its own date 2025 would be the current year with no complete month (user, 2026-12-02) |
| C9 | Year outlook shows the **forecast as it is**, with its P10-P90 range and the past median miss beside it; a part year shows the expected full year (actual + forecast) | Correcting by past misses would build in the 2020-2022 growth years |
| D1 | **Gross** of reinsurance | Premium and claims are both gross, so consistent |
| D2 | No benchmark, no trend, motor's price reaction | None given; each class leans on its own long-run record (2008-2024), not on its department: Fire +9% in most segments (gross), other FGA and Marine classes held (under target); Marine Hull not credible, held |
| D3 | Motor's lever sizes and wording; high-cost claim from motor's share | No per-department values given (known wording issue: "Mandatory garage list" on Fire) |
| D4 | The bridge starts the other lines from the expected-claims book | It is the only start at which the steps add up |
| D5 | Medical loaded without claims (blank, not priced) | No claims source yet |
| D6 | **What-If replay (P1-14): option B.** Claims stay at the actual figure (the claims sliders are not used), and customers lost to a price change take their actual claims with them (2026-11-29) | Option A (claims fully fixed) charges the price rise with the claims of customers who left, which no insurer would pay; B is the rule the replay and the plan already use |
| D7 | **What-If stress table (P1-13)**: rows = price reaction low / base / high, columns = claims at the Forecast page's P10 / as set / P90 of 12-month claims; new-business growth brings the engine's own cost per SAR of new business (2026-11-29) | Both ranges come from the data or a company setting; no stress size is invented |
| D8 | **Preset scenarios** (P1-17): No change; Conservative (price +10%, claims inflation +5%, high price reaction); Growth (price held, new business +10%, low price reaction). Saved scenarios start as draft (2026-11-29) | `config.toml [scenarios]`; the manager names the company's own presets and who approves a saved one |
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
| A5b | **Price decreases, "Grow"** (P1-9) | A segment 5+ points under target may take a decrease down to **−10%** when the extra customers raise its profit and it stays under target (`allow_decreases`, `decrease_headroom`, `premium_change_min`) | None on Oracle today. Decrease check (`fact_decrease_verdict.csv`): FGA worth testing (pays if customers react at k ≥ 11.08), Motor and Marine not worth it (k ≥ 25.20 / 35.60, beyond the believable 16). No over-target segment can reach target by a cut | Allow or not; how deep (−5 / −10 / −20%); the headroom; the strongest believable price reaction (`decrease_check_max_k`) |
| A6 | **Expense loadings** (TASK_PLAN Task 1) | Admin 10% of premium, risk margin 5%, target margin 5%; the same for every line | Each point of expense is about a point on every combined ratio | Confirm, or give the rates per line |
| A7 | **Gender and nationality** (TASK_PLAN 7) | Not used (`use_gender` / `use_nationality` = false) | None today | Allowed or not, per factor (regulation, fairness) |
| A8 | **A price inside each segment** (H5) | One price change per zone × class × policy type | — | Later: only if the GLM proves it ranks risk better (H2, H4) |
| A9 | **GLM or gradient boosting inside each segment** (H4) | The GLM (relativities at strength 0.6) shares each segment's expected claims between its policies; segment levels come from experience either way | LightGBM fits each policy's claims better on all 6 test periods (deviance 0.9950 vs 0.9964 against car-years alone; a small gain), ranks about the same (Gini 0.161 vs 0.160). Segment prices would not change | Keep the GLM (a relativity table per factor, easy to explain and file); or LightGBM (a little more accurate, explained by charts not a table); or both, LightGBM as a check |
| A10 | **How Path-to-Profitability levers combine** (2026-11-18) | Each switched-on lever acts on the combined ratio the earlier levers leave, in plan order (repricing, bonus-malus, UW controls, claims, distribution): its points × (1 − earlier lever's points / today's CR) for each earlier lever. The stacked total is then scaled so the plan stops at the target; the same capped figure drives Combined ratio after actions, Profit recovered, the glide path and the lever cards | Motor Commercial: 29.8 pts added → 27.2 pts stacked. Motor Private: 19.2 → 18.0 pts, still capped at 95% | Keep stacking; give measured overlaps between specific levers; or a different order (the order decides which lever is shown as shrinking) |
| A11 | **Today's premium as a rating factor** (price model review, 2026-11-26 to 2026-12-01; `data/real/backups/price_model_2026-11-26/`) | Not used: the GLM in use (8 factors, strength 0.6) | On step 04's own gate (6 cut-offs) the improved model (premium as a factor, large claims capped, cost trend, each factor's own strength, Motor Commercial on its own) scores **0.968 against 0.996**, better on every cut-off; it ranks risk far better (Gini 0.26 vs 0.16). But it corrects today's price rather than building one from risk, cannot see a whole year being under-priced, and would learn from its own prices once used. Vehicle make / model and claim history recover only 9% of its gain. In step 09 it moves 2 of 66 motor decisions by 1 point (segment levels come from reserving) | Keep the GLM; use the premium model as a correction on today's price, moving to explainable factors (vehicle value, no-claims level) as they arrive (recommended); or use it fully. Its value shows only when prices are set per policy |
| A12 | **Thin rating-factor levels** (2026-12-02) | A level with fewer than 30 claims in the training data gets no factor of its own and prices like the most common level (`glm_encoder` `min_claims`) | Today it moves one zone: Northern (100 policies in 2023, 56 in 2024, about 27 claims in the training years) loses its own factors (claim count 0.65, cost per claim 0.71, with wide margins) and prices like Central. Its policies' model cost roughly doubles, mostly on old years re-scored. Measured on the real run: the backtest's choices are unchanged (error 0.996431 → 0.996430), no recommended price and no alert changes (segment levels come from reserving), and only Northern's shown model claims for the last 12 months move (8.5K → 18.5K SAR). It stops a failure seen in testing: a level with 5 policies and no claim got a factor of almost zero and priced a whole later book (brokers after 2023) at nothing | Approve 30 (the same number the rare-level rule uses), or another count |
| A13 | **Which year a mid-year run prices** (P1-12, 2026-12-02) | Next calendar year (2027 for a run at 30 Sep 2026); the book is the policies written in the 12 months to the as-of date | Tested on data cut at 30 Jun 2024: priced 572,876 motor policies written Jul 2023 - Jun 2024 for 2025 | Next calendar year, or the next 12 months from the as-of date |

## B. The figures every page shows

| # | Decision | In the demo now | Effect | Options / question |
|---|---|---|---|---|
| B1 | **Reporting basis** (TASK_PLAN 8) — *finance manager* | Policies **written** in the year, their whole premium: 2024 = 358.9M. Alerts judge the same policies only inside the year (172.5M) | Finance reports 505.0M **earned** in calendar 2024, so the dashboard differs on purpose | Approve; or `year_basis = "calendar"` and rerun steps 5, 6, 7, 11, 12 |
| B2 | **Claims still to come** (TASK_PLAN 6, H12) — *actuary* | Bornhuetter-Ferguson on every policy year (expected loss ratio over 3 years, 87.2%) | 2024 CR 103.2% → **112.0%**. It lagged the 2023 fall (Direct → Broker), so 2024 claims are probably 3–9M (1–2%) high | Keep; a shorter expected-loss-ratio window; the company's own reserving factors; or an actuary's view of the 2023 break |
| B3 | **Recoveries and claim dates** (TASK_PLAN 11) — *with the DBA* | Recoveries not deducted (2021–23 later recovered 4–6%). No report dates, almost no close dates | Claims shown gross of recoveries; reporting delay cannot be measured per claim | Before or after recoveries? Can the warehouse supply report and close dates? |
| B4 | **Data cut-off and maturity** (TASK_PLAN 5) | Cut-off from the data; maturity 99% earned and 98% paid; stale warning after one cycle + 1 month | Decides which years count as reliable | Confirm (actuary for the maturity levels) |
| B5 | **Commission** (IMPROVEMENT_PLAN_V2 6g, P1-25) — *rule set by the manager 2026-11-26* | A company setting, `premium_basis`. **With**: full premium, commission an expense in every result, price and alert. **Without**: premium after commission everywhere, commission never shown. Never mixed. Demo: with. Admin by the same rule, its own setting `include_admin` (manager, 2026-11-26). Company settings only, no live page switch (manager, 2026-11-26) | Commission: profit in SAR is the same either way (admin and margins stay on the full premium); premium, loss ratio and per SAR 100 change. Admin off changes profit and prices. Page 2's result moves from +0.56M to about −68.3M with both | Which settings for this company? |
| B6 | **Very low premiums in motor** (price model review) — *underwriting* | Kept as motor policies | About 22,000 Motor Private policies a year are charged under SAR 200 a car-year (median SAR 82), one-year, single-car, almost none cancelled, and have almost no claims (0.001-0.003 a car-year against 0.12 for others). The GLM prices them like normal policies (about 250 times their claims) | What are they (an add-on, an extension, another product)? If another product, mark them in the data (a general rule) |
| B7 | **Rating inputs at sale** — *IT / underwriting* | Not in the extract | The charged premium carries information the data lacks (vehicle value: sum insured is missing for 64%; no-claims level, possibly across insurers; driver details) | Does the policy system keep them? If so, add them to the extract |

## C. How the Forecast page presents uncertainty

| # | Decision | In the demo now | Effect | Options / question |
|---|---|---|---|---|
| C1 | **A year still running on the chart** (TASK_PLAN 10) | Motor's 2024 claims are mostly estimate (recorded 159.5M, shown 348.7M: 189.2M still to come) but sit on the Actual line; the tooltip marks them Estimate | Readers may take an estimate as actual | Keep the three terms (Actual, Estimate, Forecast), or move 2024 to the Forecast line? |
| C2 | **Range on the forecast cards** (TASK_PLAN 12) | P10–P90 of how far past 12-month forecasts missed, around each card's figure: loss ratio 75.4%–163.6% (forecast 97.7%), premium 300M–647M (forecast 390.4M), underwriting −154M to +95M | Honest but very wide, and wider than on 2026-11-05 (74–129%); few past origins (2022–23), so the limits are rough | Accept; a narrower interval; fewer years; or correct the past bias in the forecast |
| C3 | **Premium-needed line** (plan §1) | Not shown | — | Should the Premium tab show the premium needed to reach the target? |
| C4 | **Large claims on the Forecast page** (v2) | Left out of both the forecast and last year, no label on the page (2026-11-23). Cap: motor the 99.5th percentile (SAR 63,000), each other line the 99th percentile of its own claims (Fire 9.86M, Engineering 2.77M, General Accident 481K, Marine Cargo 325K, Liabilities 150K; Marine Hull, 10 claims, takes Marine's 786K). Pricing keeps its own cap | Full year 2025: claims 382.1M (loss ratio 90.4%) against 423.2M (100.1%) with them; last year 368.2M against 475.4M. The other pages include them. The Forecast chart's loss ratio target (78.8%) is for full claims | Keep them out? Are the other lines' caps right (they remove 34.7M of 52.0M)? Should the page say so? |
| C5 | **Moving holidays in the motor forecast** (Ramadan, Eid al-Fitr, Eid al-Adha) | Used (`[forecast] holidays = true`), as an exception to the backtest rule: decided by the report owner 2026-11-23 | Error 12.27% against 12.79% without; the rule needed about 11.1%. Trend factor 1.091 against 1.094; forecast claims −0.9M (−0.25%). Prices: 1 of 264 changed (low case, −1 point); alerts: same 16 | Accept the exception, or forecast without them? Claims team to confirm `ACC_DATE` is the accident day |
| C6 | **Large claims left out of the report pages** (extends C4) | Left out by default on Profitability, Risk-Based and UW Controls, with a With / Without switch to add to the pages; no label or separate line, decided by the report owner 2026-11-23. Prices keep their yearly allowance for large claims | 2024 result shows +3.4M (combined ratio 99.2%); with large claims it is −112.9M (125.9%). 116.3M is left out, 95.2M of it Fire (one 92.6M claim, not paid yet) | Agree that the pages show results without large claims and without saying so? Finance to confirm before it is used for decisions |
| C7 | **Rules for leaving out large claims** (replaces the caps of C4 and C6; built 2026-11-24, live since 2026-11-24; in the open clean model.pbix: **pages show all claims unless the switch says "Large claims spread"**, the Forecast compares with last year spread and keeps every forecast claim, its ranges hold large claims at their average) | `pipeline/large_claims.py`, `[large_claims]`: cap from earlier years only, per product or class; at least 5 claims above the cap, else a lower quantile (not under 90%), else the parent's cap; recorded part only, still to come untouched; **what a line removes is charged back to the same line over 5 years, by premium, so no line looks better in total** (setting `spread_years`, per line `spread`; the main ratio keeps all claims); lists of paid / open / old claims; a warning above 25% of a line's year; the same caps in prices | 2024 left out 103.4M (was 116.3M); charged back in 2024 31.3M, and 100% over 2020-2024 in every line. Fire is charged about 16-24M a year (5 years); 14.3M in 2024 over 10 years, 11.0M over all. Engineering, Fire and Marine Cargo prices are marked as resting on a few claims (LARGE_DEPENDENT). Price changes move by under 2 points (Fire +6.6% to +7.5%, Marine Cargo -10.1% to -8.2%). No alert changes | Are 5 claims, 25% and 3 years right? Spread over 5 years, 10 or all (a rare Fire claim over 5 years makes every Fire year a loss)? A benchmark rate for Fire? Is the Fire still-to-come estimate right, as the 92.6M claim raises it? |
| C8 | **Mid-year as-of date** (P1-12, in the pipeline since 2026-12-02) | `[report] as_of_date = 2024-12-31`: the pages stay on full-year 2024 | With a mid-year extract the current year becomes the year of its date: actual so far + forecast for the rest = expected full year, then next year. Tested on data cut at 30 Jun 2024: full-year loss ratio forecast 99.8% against actual 97.2%; premium and claims about 20% under-forecast; every actual inside its range | Keep 2024 until IT sends a newer extract (needed for the mid-year view) |
| C9 | **The year outlook's forecast and range** (P1-4) | Forecast as it is, P10-P90 of the latest 12 past forecasts' misses, past median miss shown beside it. 2025: premium 349.18M, claims 370.27M, loss ratio 106.04% (range 68.79% to 150.45%) | Past forecasts mostly came in low (next-year claims median miss 1.09 today; 1.42 in the June 2024 test, from the 2020-2022 growth years), so the range sits mostly above the figure | Show it as it is (default), or corrected by the past median miss? Is a part year shown as the expected full year? |

## D. The other lines (FGA, Marine, Medical)

| # | Decision | In the demo now | Effect | Options / question |
|---|---|---|---|---|
| D1 | **Gross or net of reinsurance** (F1, F2) | Gross premium and claims (consistent). The company keeps about 14% of Fire | Gross indications: FGA −51% to −63%, Marine −4% to −7%, all low confidence. On net figures they could differ a lot | Price on gross or net? If net, the reinsurance data is needed |
| D2 | **Benchmark loss ratios, trend and price reaction** (F5) | No benchmark (each class's own long-run record is its complement, since 2026-11-19; before, its department's), no trend, motor's price reaction | Fire combined 101.3% gross (indicated +6.6%, optimizer +9% in 6 of 7 segments); Engineering, General Accident, Liabilities, Marine Cargo under target, held; Marine Hull 148.9% on 13 claims since 2009, not credible, held | Give a benchmark loss ratio per department, a trend and a price reaction, or approve "none" |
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
