# Path to Profitability: design (2026-12-13)

> **Dropped from the product (user, 2026-12-20).** The user deleted the Path to Profitability page. The product ends
> at the Portfolio Plan: the user builds, tests, reviews and submits a plan there, and its gap to target is the number
> the company tracks its own actions against, outside the report. Reason: the page depends on every company entering
> and sizing actions in APEX (form, caps, templates, manager decisions), which is too much to build and support for all
> companies, and an empty actions page looks broken.
>
> **Cleaned up the same day.** Model (open Desktop file, by XMLA): 112 measures deleted (folders 06 Repricing, 07
> Bonus-Malus, 08 UW Controls, 09 Claims Mgmt, 10 and 16 Path to Profitability) and 16 calculated tables (`PTP Plan
> Seg`, `PTP Cap Mode`, `PTP Layer`, `PTP Month`, `PTP View`, `PTP Bridge`, `PTP_Timeline`, `PTP Levers`, `Selected
> Lever`, the five `Toggle ...` tables, `BM_ClaimTiers`, `UW_CostBuildUp`). Checked first: nothing else in the model
> referenced them, no relationships, and no other page of the saved report used them. Full model backup before the
> delete: `data/real/backups/ptp_removed_2026-12-20/model_tmdl`. Pipeline: step 28 removed (`run_all.py`,
> `pipeline/28_path_to_profit.py`), the PTP caps (`settings.py`, `config.toml`, DSS_CONFIG rows 21 to 24 in
> `sql/config/dss_config_load.sql`), `[portfolio_plan] quick_to / medium_to`, the `fact_ptp_actions.m` query copy and
> the Deneb `lever_panel` spec. Kept because other pages use them: `WI Lever` (What-If) and `Best Scenario Toggle`
> (Safe Zone). 2026-12-21: `fact_lever_allocation`, step 6, `[levers]` / `[lines] levers` and the lever columns of
> `dim_report_window` removed too; the three scope measures that read the lever table (Has Motor Model Data,
> Selection Has Motor, Slicer Has Priced Segment) now read `fact_optimal_scenarios` (same 86 segments, checked on
> every zone x class x product: identical). The user deleted the `fact_ptp_actions` table in Desktop and
> saved the model (2026-12-20). The repo copy of the model (`powerbi/model`, `powerbi/report`) still shows
> the old objects until its next export. Worth keeping as an
> idea: the month-by-month "when you will see it in the results" chart, which needs only the plan, the target and the
> written-premium pattern, as a drill-through from Portfolio Plan. The rest of this file is kept as the record of the
> design, in case action tracking returns as an add-on.

Status: **design, not built.** It builds on the decisions of 2026-12-01 and 2026-12-02 (plan builder, levers netted, the
company enters its own actions) and on the mockup boards in the claude.ai artifact
`4YiFDeBss3vQouaduZURGD`, cut down on 2026-12-13 to two boards: 1 Portfolio Plan and 2 Path to Profitability. Figures here are illustrative.

---

## 1. What the page is for

Each page in the flow answers one question:

| Step | Page | Question |
|---|---|---|
| 1 | Forecast | Where do we land next year if we do nothing? |
| 2 | Optimal Price | What does the model say the price should be, segment by segment? |
| 3 | What-If | What price do *I* want for the segments I care about? |
| 4 | Portfolio Plan | One decision per segment (keep, optimal, or a saved What-If). Where does the price plan land? |
| 5 | **Path to Profitability** | **Is that plan enough to reach the target? If not, what else closes the gap, and when?** |
| 6 | Plan vs actual | Are we on the path? |

Path to Profitability is where the user stops exploring and commits. It does not recalculate prices. It takes
the plan the user confirmed, adds it up, compares it with the target, and helps the company fill any gap with
non-price actions.

## 2. The idea (user, 2026-12-13)

> Take the Optimal prices the user confirms, plus What-If for the segments they want. See where the combined
> ratio lands. If it reaches the target, good. If not, show which actions other than pricing (levers) can close
> the gap.

## 3. Strong parts

1. **It ties the report together.** The page uses the user's own choices from the earlier pages, so it is not a
   separate tool (this was the main complaint about the old page).
2. **Price first is right.** Price is the lever with the most data behind it. The other levers only cover what
   is left, so the user sees what pricing cannot solve.
3. **The answer is a clear yes or no.** "The plan lands at 96.40% against a 95.00% target, 1.40 pts short" is
   something a manager can act on.
4. **It is built from the user's own choices.** This makes it a plan builder, not a fixed lever list, which a
   product sold to many companies needs.

## 4. Weak parts and fixes

| # | Weakness | Fix |
|---|---|---|
| W1 | **Starting from today's ratio doesn't match the other pages.** Optimal and What-If work on the forecast year. Between today and that year the ratio moves on its own (claims inflation, frequency trend, price already written). If the page starts from today, the bridge can't explain that part. | Show the full bridge: **today's actual → forecast with no action** (labelled "trend and inflation") **→ after the price plan → after the actions → target.** The page still starts from today, and every step can be explained. |
| W2 | **Optimal and What-If can count the same segment twice.** | One price source per segment, chosen on the Portfolio Plan: Keep, Optimal or a saved What-If. No segment takes two. The segment table shows the source. |
| W3 | **What-If claims sliders are really levers.** If the user moved frequency −5.00% in What-If, the plan would include a claims gain with no action behind it, and the PTP claims levers would count it again. | Split the What-If sliders into **actions** (price, commission, new-business growth, admin) and **assumptions** (claims inflation, frequency, customer-reaction case). The Portfolio Plan takes only the actions. A moved assumption slider is shown as "assumption differs from the forecast" and is either (a) dropped back to the forecast or (b) turned into a company action with an owner. See decision D2. |
| W4 | **Optimal changes every time the data refreshes**, so a confirmed plan would say something different next month. | Approving a Portfolio Plan freezes the Optimal prices it uses, with the data version and date. PTP reads only the frozen copy. |
| W5 | **Customer reaction to price is a guess** (the company has no quote data, see `no-quote-logs`). | Every result shows low, base and high: "reaches the target in base and high, not in low." No single yes or no. |
| W6 | **The page can always "close the gap"** by making lever sizes as big as needed. Then it looks reassuring but means nothing. **This is the biggest risk.** | No lever is ever sized automatically to fill the gap. Each action shows **"needed to close what's left"** next to **"what the data supports"**, for example "needs 1.40 pts, data supports 0.60 pts". Labels stay: Backed by data, Company assumption, Not sized yet. The remaining gap is always shown. |
| W7 | **Actions overlap with each other and with price.** Exiting a segment also removes the premium the price plan raised. | Each action is a % change on the segment's premium, claims frequency, claims severity or expense, applied to the amounts **after** the price plan. Amounts are added up and the ratio is worked out once. Overlap is handled by the maths, not by hand-set overlap factors (this replaced the hand-set overlap shares of the earlier mockup). |
| W8 | **Which ratio?** `docs/TARGET_CR.md` says "one target, one answer" (combined ratio). The 12-02 PTP notes say loss ratio by default. | One company setting, decided once (D3). Recommendation: combined ratio, to match the target, with loss ratio shown as a check. |
| W9 | **Timing.** A price change only reaches policies when they renew. | The plan year counts only the share of policies written after each change starts, from the company's own month-by-month written pattern. The page shows the month the target is reached, not fixed 0/3/6/9/12 milestones. |
| W10 | **Stale data.** Motor data ends 2025-01-20. | Plans can be built and compared, but not committed, until the data is current (as in the mockup). |

## 5. Ways to make it more valuable

1. **Gap by segment after the plan.** Not only "1.40 pts short in total" but "these 4 segments are still above
   target after the price plan". Actions point at those segments.
2. **Safe Zone check.** Each What-If price is checked against the Safe Zone. A price outside the safe range is
   flagged on the plan ("+30.00% is above the safe range for this segment").
3. **Honest options when the target is not reached.** Besides "add an action": pick a stronger price plan, size
   the open actions, accept a later year ("reaches the target in year + 1"), or revisit the target. Time is a
   legitimate lever.
4. **Plan vs actual**. Headline level first (ratio, price written, renewals kept); action level later.

## 6. Page layout (top to bottom)

1. **Header**: scope (portfolio → line → segment), measure, forecast year, stale-data banner.
2. **Verdict**: "Does the plan reach the target?" with low / base / high, the gap left, and the month it is
   reached.
3. **Bridge**: today's actual → trend and inflation → no-action forecast → price plan (kept / optimal / What-If)
   → fixed admin on less premium (combined ratio only) → actions backed by data → company assumptions → landing,
   with the target line.
4. **Plan inputs check**: price source per segment, What-If assumption sliders that differ from
   the forecast, Safe Zone flags, drafts.
5. **Segments still above target after the plan**, ranked by points they add.
6. **Actions**: the company's actions in priority order, on/off, labels, "needed vs supported", netted effect.
   Data checks offer suggestions ("Add as action" / "Ignore").
7. **Commit and track** (blocked while data is stale).

## 7. Calculation rules

All rules are the same for every company (`product-no-hardcoded-assumptions`); sizes come from data or from the
company, never from the product.

- **Starting point.** Today = actual of the last full year (the reporting basis in force, written year in the
  demo). No action = the Forecast page's no-action result for the plan year.
- **Price plan.** For each segment, the source from the approved Portfolio Plan: Keep (no-action forecast),
  Optimal (frozen copy) or a saved What-If plan (newest value per slider per segment, as in `docs/SCENARIOS.md`).
  Only action sliders are used (W3).
- **Totals.** Premium, claims, commission and admin are added across segments, then ratios are worked out once.
  Admin is a fixed amount when volume falls (as on the Portfolio Plan board).
- **Actions.** Each is a % change on premium, frequency, severity or expense for named segments, with a start
  month. Applied to the post-plan amounts; several actions on the same item multiply. The effect shown for an
  action is the ratio drop when it is added after the actions above it in the company's priority order.
- **Needed vs supported.** Needed = the gap left when the action's turn comes. Supported = the size the data check
  measured (or "company assumption, entered by X on date").
- **Range.** Low / base / high customer reaction from the company's price-sensitivity setting, widened by the
  forecast's past error. No fixed confidence bands.
- **Timing.** Each change counts in the plan year in proportion to the written premium after its start month,
  from the company's own monthly pattern.
- **Lines without claims** (Medical) show the no-data state and are left out of the ratio, never as zero.

## 7b. During-the-year chart: quick wins, medium term, full plan (added 2026-12-13)

**Question it answers:** the bridge shows the full effect of the plan; this chart shows *when* that effect
arrives, month by month through the plan year.

**Lines** (each one adds to the line before it):

| Line | What it holds |
|---|---|
| No action | The Forecast page's monthly no-action ratio (with its seasonality), dashed grey |
| Quick wins | Price plan + actions starting in months 1 to `quick_to` |
| Medium term | + actions starting in months `quick_to`+1 to `medium_to` |
| Full plan | + all later actions. Hidden, with a note, when the later actions are not sized yet |
| Target | Dashed line at the company target |

- **Phase comes from the start month**, not from a label someone types: `quick_to` and `medium_to` are company
  settings (demo: 3 and 6), so the same action always lands in the same phase. Each action needs a start month in
  APEX (already in build step 5).
- **The price plan is a quick win:** it applies to business written from its start month (demo: January). A
  company that wants price shown apart can switch a setting to draw "Price plan" as its own line; default off, to
  keep the chart to the three lines asked for.
- **Two readings, one switch:** *Each month* = the ratio of business written that month (shows the steps when
  actions start, and seasonality). *Year to date* = the running result; its December point is the plan-year result.
- **Three numbers under the chart:** plan-year result (January to December), the December run rate (what next
  year starts from), and months at or under target (with seasonality, one good month is not "target reached").
- **Why the plan-year result is worse than the full effect:** an action that starts in June counts for 7 of 12
  months. In the mockup's base case the full effect is 95.60%, the plan year ends at about 96.08%, and December
  runs at 95.80%. The verdict must say which of these it uses (decision D5).
- **Written basis:** a change reaches every policy written after its start month, so each line steps down at the
  start month. On an earned basis the same change would build up over the following 12 months; if the company's
  basis is earned, the step becomes a ramp from the earning pattern.

**How to build it:**

1. Step `28_path_to_profit.py` writes `fact_ptp_monthly`: plan year × month × segment × case with the no-action
   premium, claims, commission and admin amounts (from the seasonal forecast, `07_forecast_seasonal.py`) and the
   price plan's amounts from its start month. Amounts, not ratios, so totals add up.
2. The actions table (APEX) carries `start_month`; `phase` is worked out from the settings, not stored.
3. In Power BI, a small disconnected table `PTP Layer` (No action, Quick wins, Medium term, Full plan, with a sort
   order) goes on the line chart's legend. One measure: claims and expenses with the actions whose phase ≤ the
   layer and whose start month ≤ the month applied as factors (`PRODUCTX`), divided by premium the same way. The
   action switches stay live in DAX, as in build step 6.
4. A second measure for year to date (`DATESYTD` over the month column, on the amounts, then the ratio), and a
   field parameter or a small slicer for *Each month / Year to date*.
5. The target is a constant line from the same target measure the other pages use. Native line chart; Deneb only
   if end-of-line labels are wanted.

## 7c. Saving the plan (user, 2026-12-17)

One draft for the whole company, plus submitted versions, in the results database (APEX takes the tables over later):

| Table | Holds |
|---|---|
| `dbo.PortfolioPlan` | `VERSION_NO` 0 = the draft (every save replaces it); 1, 2, ... = submitted versions; who, when, note |
| `dbo.PortfolioPlanPick` | one row per version and chosen segment: `keep`, `optimal`, or `whatif` + the plan key (S41) |

Flow:
1. The **Save plan** button opens `[PP Save Link]` → save service `GET /plan` with the page's picks (`[PP Picks Code]`) and its ratio.
2. The save page shows the draft with the new picks on top (marked "changed now"); a pick replaces the draft's choice for that segment, other draft choices stay.
3. **Save draft** replaces the draft. **Submit as vN** saves the draft and adds version N.
4. **Update report** (`/plan/update`) reruns step 27 for both result bases, then refreshes the published report (Desktop: press Refresh).

What reads it (`portfolio_plan.py`):
- The page starts from the **draft** (`fact_portfolio_plan.csv` → `Is Default` in `PP Choice Seg`). Segments not in the draft keep their price.
- Plan **PP** (Path to Profitability) is the **latest submitted** version; with none submitted, every segment keeps its price.
- Without `[results_db]`, the old file `portfolio_plan.csv` is both draft and plan.

## 7d. The minimal page (user, 2026-12-20)

Only one page is built: the "Main" board of the canvas artifact `KwoATRhvynboyZ9ao8UwCY`. It has three blocks: the
verdict, where the gap is, and what closes it. The bridge from today, the during-the-year chart (7b), data-check
suggestions and plan vs actual are left out so the page stays simple. How "What closes it" is worked out is in
"Rules for What closes it" below (R1 to R21; the canvas's Logic and Rules boards were removed on 2026-12-20).

| Block | Measures (folder `16 Path to Profitability`) |
|---|---|
| Header | `PTP Plan Version Text`, `PTP Draft Note` (blank when the draft matches) |
| Verdict | `PTP Verdict Title`, `PTP Verdict Text`, `PTP Landing CR`, `PTP Reached Cases` |
| Four numbers | `PTP No Action CR`, `PTP Price Plan CR`, `PTP Landing CR`, `PTP Target` |
| Where the gap is | rows `fact_portfolio_plan` zone / class / type; `PTP Seg Price Change`, `PTP Seg CR`, `PTP Seg Gap Pts`; visual filter `PTP Seg Above Target` = 1 |
| What closes it | rows `fact_ptp_actions` NAME, SCOPE, BASIS_LABEL, CHECK; `PTP Action Gap At Turn` (still needed), `PTP Action Delivers`; total `PTP Gap Left` |

Logic fixed on 2026-12-20 (DAX only, open Desktop model; old expressions in
`data/real/backups/ptp_minimal_2026-12-20/before.md`):

1. **Volume.** ITEM `premium` means volume (restrict, exit, grow): premium, claims and commission change together;
   admin stays fixed. `PTP Plan Seg` gained the column `PP Commission` (admin = `PP Expenses` − `PP Commission`).
2. **Timing.** Without a month on the visual, `PTP CR` gives the plan-year result: factor = 1 + change × share of
   the year's written premium after the start month (`PTP Month Weight`). On the year chart an action is fully on from
   its month, as before. `PTP Full Effect CR` is the same as if every action ran the whole year.
3. **Switched off.** Step 28 reads an `ON` column (yes by default; `--off` on `add`). An action switched off is listed
   with BASIS_LABEL "Switched off" and SIZED false, so it counts in no measure. The page has no live switches and no
   slicer on `fact_ptp_actions` (`PTP Action Effect` removes that filter).
4. **Segments.** `PTP Seg ...` read the latest submitted plan (`PTP Plan Seg`), never the draft or live picks.
   Over all segments `PTP Seg Gap Pts` adds up to the plan's gap; segments below target are negative.
5. `PTP Reached Cases` returned blank instead of 0.

Checked by DAX on 2026-12-20: with no actions every number is as before (102.36%, 7.36 pts short, nothing submitted
yet). The segment gaps add up to 7.36 pts; the 20 segments above target add 12.75 pts and the rest take 5.39 off. A
test with severity −3.00% from January and volume −10.00% from April on Central / Motor Private / Third Party gave
100.02% from the measure's logic and by hand (April share 0.75).

### UW-04 on the minimal page (2026-12-20)

Task UW-04 ("read lever caps from DSS_CONFIG; combine levers in sequence instead of adding them; show the uncapped
result with a target marker; group levers as underwriting actions vs claims actions") is done on this page, with
**no new columns** (user 2026-12-20): `fact_ptp_actions` keeps its 19 columns and its query is unchanged.

- **In sequence:** already the rule (R4 to R6): each action works on what the ones above it left; amounts multiply,
  the ratio is worked out once.
- **Caps from DSS_CONFIG:** rows `PTP_CAP_FREQUENCY`, `PTP_CAP_SEVERITY`, `PTP_CAP_VOLUME`, `PTP_CAP_EXPENSE`
  (percent, 100 = no cap; `sql/config/dss_config_load.sql`, CF_KEY 21 to 24). Optional: with no row the values
  in `config.toml [portfolio_plan.action_caps]` are used (demo defaults 10 / 10 / 50 / 20, manager to set).
  Step 28 writes CHANGE = the size counted (at most the cap). A capped action gets a second set of rows:
  BASIS_LABEL "Above the cap", SIZED false, CHANGE = the part above the cap, so (1 + counted) x (1 + above) =
  1 + entered. Those rows never count.
- **Uncapped result with a target marker:** `PTP Uncapped CR` adds the "Above the cap" rows back (hidden table
  `PTP Cap Mode`, never on a slicer; `PTP CR` multiplies each action's rows per segment before timing).
  `PTP Actions Capped`, `PTP Cap Note`, `PTP Action Delivers As Entered`. On the page: one bar with the landing at
  the caps, the uncapped landing as a marker, and the target line.
- **Groups:** from ITEM, no column: frequency and severity = Claims actions; premium (volume) and expense =
  Underwriting actions (`PTP Action Group`). On the page: two table visuals, each with a visual filter on ITEM;
  `PTP Action Delivers` gives each group's total. A company cannot move one action to the other group.
- **Actions table fields:** PRIORITY, NAME, SCOPE (columns); `PTP Action Basis` (not the BASIS_LABEL column, so a
  capped action stays one row), `PTP Action Gap At Turn`, `PTP Action Delivers`, `PTP Action Status`.
  Below: `PTP Gap Left`, `PTP Actions Summary` (counted actions, points resting on assumptions: R9).
- The ±90.00% limit in step 28 is gone; only a change below −100.00% is refused (a full exit is −100.00% volume).

Checked 2026-12-20: with no actions every number is unchanged. On five sample actions (deductible −3.00%, volume
−10.00% from April, frequency −30.00% capped at −10.00%, one switched off, one not sized) the new `PTP CR` logic,
run as a DAX query, matched entering −10.00% (with caps) and −30.00% (without caps) directly. Step 28 wrote the
rows as designed. The live measures were not run on those rows: a refresh from outside Desktop does not reload the
CSV tables; refresh `fact_ptp_actions` in Desktop once the company has entered actions.

### Rules for What closes it (2026-12-20)

Moved here from the canvas's Rules board, which is no longer kept. The same rules for every company: sizes come from
the company's data or the company itself, never from the product.

| # | Rule | Why |
|---|---|---|
| R1 | An action's size never comes from the gap. It comes from a data check or is typed by the company. | Otherwise the page always closes the gap and means nothing. |
| R2 | One action changes one item (frequency, severity, volume or expense) for named segments, by one %, from one start month. | Every action stays measurable and can be tracked later. |
| R3 | No price actions here. Price lives only in the Portfolio Plan. | Price would be counted twice. |
| R4 | Actions apply after the price plan, in the company's priority order. Each one works on the amounts left by the actions above it; effects multiply. | No double counting between actions, or with price. |
| R5 | The ratio is worked out once, from total amounts. Points from different actions are never added up. | Amounts add up; ratios do not. |
| R6 | Delivers = the drop in the ratio when the action is added after the ones above it that are on. Still needed = ratio before it − target. | Changing the order changes how the total is split, never the total. |
| R7 | Only sized actions count. "Not sized yet" is listed but cannot be switched on. | Shows the gap honestly while the company works on the size. |
| R8 | A "Backed by data" size cannot be typed over. Changing it makes it a company assumption, with who and when. | Keeps the label true. |
| R9 | The page says how much of what the actions close rests on company assumptions. | A manager sees how firm the answer is. |
| R10 | A company assumption bigger than any change seen in that segment's own history is flagged "beyond what the data shows". It still counts. | The limit comes from the data, not from the product. |
| R11 | Timing: an action counts only for business written after its start month, from the company's monthly written pattern. The verdict uses the plan-year result; the full-year effect sits beside it. | A June action cannot deliver a full year in the plan year. |
| R12 | Volume actions (restrict, exit) remove premium, claims and commission together; admin stays fixed. On the loss ratio basis admin is not in the ratio. | An exit can raise the expense ratio; the page shows that. |
| R13 | Two actions on the same item and segment multiply and are flagged "overlaps with #". | Stops two people claiming the same saving. |
| R14 | Low, base and high each start from their own plan amounts; the action % is the same in each. | The verdict can say "reaches it in base and high, not in low". |
| R15 | Lines without claims (Medical): claims actions are not offered and the line stays out of the ratio. | Nothing may error or count as zero. |
| R16 | The page has no switches: an action is on or off where it is entered (APEX), and that saved set counts. **Under review:** the 2026-12-20 mockup shows a switch per action (user comment); not decided or built. | Everyone sees the same answer; plan vs actual later tracks the same actions. |
| R17 | An action counts at most the company's cap for its item (DSS_CONFIG). The part above the cap is its own "Above the cap" line, never counted; the result without caps is shown beside the verdict. | One optimistic size cannot carry the verdict; the manager still sees what was entered. |
| R18 | Actions are grouped as underwriting or claims actions, each with its total. The group follows the item: frequency and severity = claims; volume and expense = underwriting. | Each team sees its own share, with no extra field to keep. |
| R19 | A price change that comes with an action (for example the premium discount for a higher deductible) goes into the Portfolio Plan as a What-If price for that segment. The action carries only its claim or cost effect. | Entered as an action alone, a deductible shows the saving but not the premium given up, so it is overstated. |
| R20 | An action is sized on the business left after the plan's prices: "restrict new business −40%" means 40% of what remains after the price reaction. Help text where actions are entered says so. | The page applies actions after the price plan (R4). |
| R21 | Actions are added on top of the plan; the plan's prices never include them (the optimizer does not read `fact_ptp_actions`). If a plan is ever re-priced to include an action, that plan must record which actions and sizes it includes, and the page counts only the others. | Otherwise the same saving is counted twice. |

Adding actions on top of the plan is correct while R3, R19, R20 and R21 hold: the plan's prices are a decision
already made, and nothing in them includes an action. Not re-pricing can only make the plan less efficient (a segment
with a claims action could have taken a smaller increase for the same result), never wrong.

**Worked example** (combined ratio, base case, target 95.00%, illustrative amounts in millions):

| Step | Premium | Claims | Commission | Admin | Ratio | Still needed | Delivers |
|---|---|---|---|---|---|---|---|
| After price plan v3 | 100.00 | 68.00 | 12.00 | 16.40 | 96.40% | | |
| A1 Raise the deductible: severity −3.00% on 15.00 of claims, from January (share 1.00) | 100.00 | 67.55 | 12.00 | 16.40 | 95.95% | 1.40 pts | 0.45 pts |
| A2 Restrict new business: volume −40.00% on 5.00 of new business at 112.40%, from April (share 0.75) | 98.50 | 65.86 | 11.82 | 16.40 | 95.52% | 0.95 pts | 0.43 pts |
| A3 Recovery follow-up: switched off | | | | | | | not counted |
| A4 Survey fleets: not sized yet | | | | | | | not counted |
| Gap left | | | | | 95.52% | 0.52 pts | 0.88 pts closed |

With A2 first, A2 delivers 0.43 pts and A1 0.46 pts; the landing is still 95.52%. A2 delivers less than its size
suggests because only 0.75 of the year's new business is written after April, and admin stays at 16.40 on less
premium.

**Defaults chosen for the manager to confirm:** order is the company's priority, not largest first (R4, R6); caps
10.00% frequency, 10.00% severity, 50.00% volume, 20.00% expense (R17); oversized assumptions are flagged but still
count (R10); the verdict uses the plan-year result with the full-year effect beside it (R11).

## 8. Build plan

| Step | What | Where |
|---|---|---|
| 0 | Decisions D1–D4 with the manager | `docs/MANAGER_DECISION_PACK.md` |
| 1 | Portfolio Plan save: one record per plan (name, status draft/approved, who, when, data version) and one row per segment (source: keep / optimal / What-If plan id, frozen price and volume kept) | `dbo.Scenarios` family via `save_service.py`; `27_scenarios.py` |
| 2 | Freeze Optimal on approve: copy the plan's segments from `fact_optimal_scenarios.csv` into the plan rows | `27_scenarios.py` (or a new step) |
| 3 | New step `28_path_to_profit.py`: per segment and per case (low/base/high), build the bridge amounts (actual, no action, after price, after actions), the timing, and the checks (assumption sliders, Safe Zone, drafts) | `pipeline/`, outputs `fact_ptp_bridge`, `fact_ptp_segment`, `fact_ptp_checks` |
| 4 | Data checks as suggestions (small-claims share → deductible, segment above target for N years → restrict, large-claim drivers, recovery rate where data exists); each check can be switched off | step 28, reading existing outputs (`26_claim_patterns.py`, `recoveries.py`, alerts) |
| 5 | Company actions table in APEX: plan id, segment(s), item (premium / frequency / severity / expense), % change, start month, owner, label, entered by and when. CSV/command line until APEX exists | APEX later; config CSV now |
| 6 | Power BI page: verdict cards, bridge, inputs check, segment table, action list. Action on/off switches multiply the factors in DAX (`PRODUCTX` over selected actions per segment), so switching needs no refresh | report |
| 7 | Remove the old lever logic: `06_lever_allocation.py` sizes, `[levers]` config, `PTP Levers` text, `PTP_Timeline`, `PTP Target CR` | `docs/PRODUCT_RULES.md` §6 |
| 8 | Plan vs actual tracking, headline level | later |

## 9. Open decisions

**Demo defaults (2026-12-13, provisional, manager to confirm):** the build uses each recommendation below, plus: a
segment with no decision keeps its price (`[portfolio_plan] default_decision = "keep"`, user 2026-12-15; it was "optimal" before).

**Build status (2026-12-13):** P1 data is built. The Portfolio Plan is plan `PP` in `dim_scenario` /
`dim_scenario_segment`, written by step 27 through `pipeline/portfolio_plan.py`, with `fact_portfolio_plan.csv` for the
segment table. Decisions: `python pipeline/27_scenarios.py portfolio choose|approve|reopen`. Measures are in the
model's folder `15 Portfolio Plan` (`PP ...`). On real data, all 86 segments on Optimal give a 92.62% combined ratio
against 104.64% with no change (base), the same as the optimizer.

**Decision buttons (2026-12-14, user's rule: no saving, the page is a live sum):** the Portfolio Plan page has one
Deneb visual (`powerbi/deneb/portfolio_choice.vega.json`, Vega, cross-filtering on, selection mode Advanced): a row per
segment with Keep / Optimal / What-If buttons, premium, no-change CR, price and plan CR. It reads the calculated table
`PP Choice Seg` (every segment at each choice and price-reaction case, priced once by the What-If engine at refresh:
Keep = P1, Optimal = plan `PO`, What-If = plan `PW`, both written by `pipeline/portfolio_plan.py`; `SegNo` and `PickKey`
number segments and buttons, because names can hold quotes). A click cross-filters `PP Choice Seg` to the picked
buttons: one pick per segment, a second click on the picked button drops it, "Clear picks" drops all. Segments with no
pick take their default (`[portfolio_plan] default_decision`), shown as the filled button. The cards (`PP Combined
Ratio`, `PP Gap To Target`, `PP Profit Change`) add up the picks (`PP Sel ...`) at once; nothing is saved. A segment's
What-If is the latest saved plan made for that segment (its selection names it); plans saved on the whole portfolio
are not offered per segment. No other visual on the page may filter `PP Choice Seg` (the buttons' own numbers would go
blank). Tested 2026-12-14: Keep on Central / Motor Commercial / Third Party = 93.29%, plus What-If #38 on Central /
Motor Private / Comprehensive and #41 on the first = 93.32%, both equal to the DAX check. With no pick the page equals
plan `PP` (92.62% base). P2 still uses plan `PP` (defaults): a pick made on P1 does not reach P2.

**Scroll position (2026-12-14):** Power BI redraws the Deneb visual after every click, which sent its own scrollbar back to the top. The list now scrolls inside the spec (mouse wheel or its own thin scrollbar, headers fixed), and each click also selects that segment's `Marker` row in `PP Choice Seg` (Choice Sort 9, PickKey = SegNo*10+9, never priced, not available, so the PP Sel measures and PP Sel Picks ignore it). After the redraw the spec centres the list on the marked row, so it stays where you clicked. 'Clear picks' leaves only a marker for the row in the middle of the view. Tested in Desktop: pick and unpick of What-If #44 on Eastern · Fire · Fire kept the place; totals back to 92.62% / 50.29M.

**Segment picker, phase 1: every What-If plan per segment (2026-12-15, user's choice "option B"):** the picker design
(canvas mockup "Segment picker") lets a segment pick any What-If plan made for it, not only the newest. Step 27 now
also writes `fact_whatif_plan_option.csv`: one row per segment and plan, `OPTION_NO` 2, 3, ... newest first (0 = Keep,
1 = Optimal on the page), with `OPTION_KEY`, `PLAN_LABEL`, saved by/at, status, the plan's decisions and the
assumptions left out. Each plan is also one more plan `PW_<key>` (`KIND` "Portfolio") holding only its decisions for
its own segments (frequency trend, claims inflation and price reaction left at the forecast, the same rule as `PW`),
so the model prices every option the way it prices `PW`. Rules: a plan saved on the whole portfolio is not offered;
a plan that changes no decision (only assumptions) is not offered; a plan left out by step 27's checks (price off the
grid) is not offered. Real data 2026-12-15: 23 options for 13 segments, 15 plans, up to 8 on Western / Fire /
Property All Risks. `PW`, `PO` and `PP` are unchanged by this step. Still to do (phase 2, Desktop): load the table,
one `PP Choice Seg` row per option (`Option No`, `PickKey` = SegNo x 100 + Option No), `PP Sel ...` by option, and a
filter on the three Scenario slicers (Optimal Price, What-If Pricing, Safe Zone) so the helper plans `PO`, `PW` and
`PW_...` do not show there (today `PO` and `PW` already do). Saving: one company draft, saved any time; the latest
submitted plan counts (user 2026-12-15); refresh after save is allowed.

**Segment picker, phase 2: model (2026-12-15, Desktop, through the modelling tool; DAX only, no Power Query change):**
`PP Choice Seg` now has one row per segment, case and OPTION (1,062 rows; the old definition is kept in
`data/real/backups/plan_options_2026-12-15/PP_Choice_Seg_before.dax`). New columns: `Option No` (0 Keep, 1 Optimal,
2, 3, ... the What-If plans newest first, 99 marker), `Plan Label`, `Plan Saved At`, and the calculated column
`Option Key` = SegNo x 100 + Option No (the picker's button key). The plans come from the `PW_<key>` plans in
`dim_scenario_segment`, ranked by `SAVED_AT`. P1 is untouched: `Choice Sort` keeps its meaning (3 = the newest What-If,
P1's button) and the older plans get `Choice Sort` 9, which P1's spec does not draw, with a negative `PickKey`, so a
P1 click never picks them. A segment without a plan keeps one greyed What-If row. `PP Sel Premium / Claims / Expenses`
now pick by `Option No` (two picks in a segment: the higher Option No), and they, `PP Sel Picks` and the new
`PP Picks Code` count ANY filter on `PP Choice Seg` as a pick (`ISFILTERED ( 'PP Choice Seg' )`), not a list of
columns. `PP Picks Code` is what the Save link will carry: picked segments only, `segment~K|O|S38` joined by commas,
segment names URL-encoded. Checked in DAX: with Keep, Optimal and the newest What-If the table gives the same premium
and claims as before for every segment and case; marker only = no pick; P1 Keep or What-If picks and a picker pick of
an older plan (#32 on Western / Fire / Property All Risks) add up correctly. After the full refresh of 12:18 (the
optimizer files were rewritten at 12:05, which changed 15 Optimal prices) the checks were rerun and pass: Optimal
prices in `dim_scenario_segment` match `fact_portfolio_plan` for every segment, each of the 86 segments has exactly
one default row, and the plan with no picks lands at 91.53% (base case; was 92.62% on the older optimizer run).
Keep on Central / Motor Commercial / Third Party gives 92.18%; #32 on Western / Fire / Property All Risks gives 91.12%.

**Segment picker, phase 3: the visual (2026-12-15):** one Deneb (Vega) visual, `powerbi/deneb/segment_picker.vega.json`,
built by `powerbi/deneb/segment_picker_gen.py` (edit the script, not the JSON). It draws the tree
(Portfolio > Zone > Class > Policy type; clicks there only move around), the decision card (Keep / Optimal / What-If of
the open policy type, the What-If plan list when a segment has more than one plan, or Keep / Optimal / What-If for the
whole zone or class) and the list of picks with Undo. A pick cross-filters `PP Choice Seg` by `Option Key`: the other
segments' picks, the new option, and the Marker rows of the place clicked (one segment, or every segment of the zone or
class), so the redrawn visual opens where you were. Picking a segment's default, or the option already picked, drops the
pick. The effect line on each button is current totals - this segment's current option + this option, from the option
rows (no extra DAX). Ratios are (claims + expenses) / premium, as `PP Sel`. Tested in a browser on the model's rows:
#32 on Western / Fire / PAR, Keep for all of Central / Motor Private, What-If on Central / Motor Private / Third Party,
Undo, and dropping a pick give 91.12%, 99.25%, 97.60%, 98.03% and 91.76%, the same as the `PP Sel` measures for those
filters. Save draft / Submit are phase 4. The headline numbers are ordinary Power BI cards on the page (user's choice,
12-15): `PP Combined Ratio`, `PP Gap To Target`, `PP NC Combined Ratio`, `PP Profit Change`.

**P2 model (2026-12-13):** `PTP Plan Seg` (hidden calculated table) stores the PP and no-change amounts per segment and
case, so P2 measures (folder `16 Path to Profitability`) add up stored amounts. Helper tables `PTP Layer`, `PTP Month`,
`PTP View`, `PTP Bridge`; company actions come from `fact_ptp_actions` (step 28). The P2 page itself is not built yet.

| # | Question | Recommendation |
|---|---|---|
| D1 | Start the bridge from today's actual or from the no-action forecast? | Today's actual, with the full bridge (W1) |
| D2 | What-If claims sliders (inflation, frequency): assumptions or levers? | Assumptions. A moved one is flagged and must become a company action with an owner to count |
| D3 | Combined ratio or loss ratio as the PTP measure? | Combined ratio (matches the target), loss ratio as a check |
| D4 | Does approving a plan freeze the Optimal prices? | Yes, with the data version and date |
| D5 | Does the verdict use the full effect or the plan-year result (actions count only from their start month)? | Plan-year result for the verdict, with the December run rate next to it |
| D6 | Phase cut-offs for quick wins and medium term (start month) | Company setting; demo 3 and 6 |

## 10. Not in scope

- Reinsurance (`no-reinsurance-in-model`).
- Customers moving between segments inside the company after a price change.
- The underwriter worklist (APEX, later).

**Segment picker, design pass (2026-12-15):** the default is now Keep (no change) for every segment, so the plan
starts at 103.41% and every pick is a price someone chose. The picker shows the current choice as a pink button with
a red border and a ✓ (no blue). In the tree, the ratio is black, or red when it is above target. A box holding a pick
is pink with a red tag that says what was picked (a policy type) or how many picks are inside (a zone or class). The
premium amount and segment count left the boxes (they stay in the tooltip). The What-If button of a segment with
several saved plans reads "What-If · n saved plans" and opens a list with radio buttons, a Close link and the effect
of each plan. "Your picks" is only the list of picks with Undo: the two ratio tiles are gone (the page's Power BI
card shows the ratio). Checked in Desktop by DAX: no picks 103.41%, #32 102.92%, #32 + TP What-If 100.98%,
TP What-If only 101.43%, all equal to the visual.
