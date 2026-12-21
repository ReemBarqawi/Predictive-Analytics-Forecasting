# Renewals, new business and retention (P1-26)

How the product defines, calculates and shows renewals, new business and retention. Figures are the
2026-12-09 Oracle run after the gap fixes (motor, priced year 2024, base price sensitivity). Section 1 quotes the
figures the manager saw (before the fixes).

## 1. What was wrong: "Policies kept" at about 14% (P1-26 a)

The What-If and Safe Zone cards had a row **Policies kept** that compared two different groups of policies:

| Column | Measure | What it counted | Value at 0% |
|---|---|---|---|
| No change | `WI Cur Retained Policies` | an estimate of the **whole book**: expected renewers ÷ the exposure-weighted renewal share | 291,697 |
| Scenario | `WI Scn Retained Policies` / `SZ Retained Policies` | only the policies **expected to renew** (sum of each policy's renewal chance) | 41,592 |

41,592 ÷ 291,697 = 14.26%, which is the measured motor renewal rate (14.34%). So the row did not show policies
lost to the price; it showed that only about one policy in seven renews at all. **Customers kept** stayed at 100%
because it compares like with like: customers kept at the price ÷ customers who would renew at no change.

Not a filter or relationship fault: the counted table (`fact_scenario_results`) and its grain (segment × case ×
price) were right; the two columns simply had different denominators. The No change figure was also not a real
count (291,697 against 421,394 policies in the book), because exposure and the forecast scaling bend it.

A later change (commit d50478e) renamed the row "Policies" and put next year's whole book (renewers + new
business) in the Scenario column, which hid the 14% but left the No change column on the estimate.

## 2. The rebuilt measures (P1-26 b)

One base count, and two "kept" shares that use the same rows, case and price filter:

| Measure | Definition | At 0% (motor) |
|---|---|---|
| `Policies in force` | distinct policies in the priced book: `SUM(fact_scenario_results[book_policy_count])` at 0%, selected case | 421,394 |
| `Renewing Policies No Change` | policies expected to renew if the price does not change = Σ each policy's measured renewal chance (step 17), on the Forecast page's renewals (P1-10) | 39,086 (9.28% of the book) |
| `Policies kept` | policies expected to renew at the What-If price (or plan, per segment) | 39,086 |
| `NB Policies` | next year's new-business policies: new-business premium at today's price ÷ the segment's average premium of its **new** policies in the priced book (`nb_policy_count`, gap 4) | 420,672 |
| `Policies Kept %` | `Policies kept` ÷ `Renewing Policies No Change` (policy-weighted) | 100.00% |
| `Customers Kept %` | renewing exposure at the price ÷ at no change (exposure-weighted; = `WI Scn Retention`, the optimizer's floor measure) | 100.00% |
| `SZ Policies Kept %` | the same on Safe Zone, at the selected cell's price | 100.00% |

Both shares are exactly 100% at 0% (the plan item asks within 1%) and fall together as the price rises; they
differ only in weighting (policies vs years of cover). `Policies in force` matches the SQL count in
`sql/view_checks/02_policies_in_force.sql` (Oracle, motor, 2024, premium after commission > 0).

The cards' **Policies** row now starts from `Policies in force` (the real count) instead of the estimate:
`WI Cur Retained Policies` (used only as the Today column of the What-If, Safe Zone and Rec KPI cards) is now
`[Policies in force]`, and next year's count (`WI Scn Book Policies`, `SZ Book Policies`) is renewers kept +
`nb_policy_count` instead of new-business premium ÷ the renewers' average premium. Measures are in
`measures table` → `04 What-If\Retention` (`SZ Policies Kept %` in `05 Safe Zone`). Checked in Desktop 2026-12-09:
both shares 100.00% at 0% on every book; at +10% 95.11% (policies) vs 95.28% (customers), at +20% 90.44% vs 90.76%.

Source columns: step 09 writes `book_policy_count` (distinct `POLICY_NO` per segment's priced book) and
`nb_policy_count` as the last two columns of `fact_scenario_results.csv` (Power Query adds them by name).

## 3. Definitions

### Renewal
- **Manager's definition (2026-12-01):** the same policy renewed. A customer insuring a new car is new business.
- **What the data allows today (P1-26, `pipeline/renewal_link.py`):** a **policy** renews when one of its cars
  (chassis number) is insured again **by the same owner** from 30 days before to 60 days after its cover ends (the
  company's window, `config.toml [business] renewal_early_days / renewal_late_days`, APEX later; 2026-12-21: the data
  cannot set it, as the gap between a car's covers fades smoothly to about a year with no break). The
  owner is matched by the customer's age, which must step by 0-2 years between the two covers (93.4% of same-car
  links do; the other 6.6% are sold cars, so new business). A fleet counts as one policy. Step 17 (rates), the
  Forecast page's split (premium_drivers) and step 09 (new-business premium per policy) all use this one rule. The policy number cannot be used: it changes at renewal (the 2023 move from
  Direct to Brokers changed almost every renewed policy's key); the previous-policy field `ECAR_PREV_REN_ID` is
  about 1% filled. The renewal endorsement (`CARCDE.CAR_INS_ENDT`, `ECAR_ENDT_TYPE = 3`, checked 2026-12-09 with
  `tools/check_renewal_endt.py`) marks only 187 policies in 2019-2025 (53 in 2024, against about 71,000 renewals
  found by the car link); 93% of those are renewals by the car link too, so it confirms the link but cannot
  replace it. The live `FIRCDE.FIR_INS_ENDT` holds 8 rows (2026) and no type 3.
- **Source:** `DTWCDE.V_UW_DATA` (policies) + `sql/vehicles.sql` (chassis per policy).
- **Calculation:** renewal rate per segment (zone × class × policy type) = renewed policies ÷ expiring policies,
  over a window of years chosen by backtest (3 years for motor: Nov 2021 to Nov 2024, 1,943,517 policies), blended
  toward the class and the portfolio by credibility. Motor: 13.5% (was 14.3% counted in cars; Private Third Party
  13.5%, Private Comprehensive 11.7%, Commercial 22.9-31.9%, Rent a Car 14.9-23.1%); FGA 12.1%; Marine 1.3%.
- **Shows:** Forecast page (renewals of policies expiring each month, step 07 / `premium_drivers`), premium card
  tooltip and the Renewals rows of the HTML cards (Rec KPI, What-If impact, Safe Zone, Expense detail).

### New business
- **Definition:** written premium that is not a renewal of a car insured with us just before.
- **Calculation:** step 07 forecasts next year's written premium as renewals of known expiries + new business
  (its own time-series model); step 09 takes each segment's new-business premium from it (`fact_new_business.csv`).
  At a price change new business moves with the same relative volume as the renewers (no quote data: an
  assumption, the sensitivity cases give the range) and its claims and expenses follow the renewers' rates per riyal.
  New-business policies = new-business premium ÷ (1 + price) ÷ the average premium of the segment's new policies
  in the priced book (motor: 350,752 of 421,394 policies are new, average 747 SAR against 1,126 for renewals).
  How strongly new business reacts to price is its own setting, `[optimizer] nb_price_reaction` (1 = like the
  renewers, the demo default; decision pack A4d).
- **Forecast page:** step 07's backtest picks the premium model. With the per-policy rule "renewals + new
  business" (25.8% error ±2.3%) no longer beats "total" (28.0%) by more than its noise, so the total model sets
  the premium (next 12 months 367.86M; it was 330.69M with the drivers model). The page still shows the split
  (user's choice, 2026-12-09): renewals = known expiries × each segment's renewal premium ratio (63.96M), new
  business = the rest (303.91M).
- **Shows:** same places as renewals (the New business rows), and inside next year's Premium / Policies.

### Retention
- **Customers kept** (`WI Scn Retention`, `SZ Retention`, `Curve Retention`): exposure kept at the price ÷
  exposure kept at no change. This is what the optimizer's floors test (segment 89%, portfolio 94%,
  `floor_basis = "relative"`).
- **Policies kept %**: the same on a policy count (new, section 2).
- **Calculation:** each policy's chance to renew at price change pc is `1 / (1 + exp(-(logit(p0) - k_i × pc)))`,
  p0 = its segment's measured renewal rate, k_i = the price sensitivity case's k rescaled to p0 and tilted by risk
  (`risk_gamma`). No quote logs exist, so k is a manager-set assumption shown as low / base / high.
- **Shows:** What-If impact card, Safe Zone card and map tooltip ("Customers kept"), Optimal Price chart, the
  retention rules on both cards, Replay last year (customers factor k).

## 4. Review: ready for production? (P1-26 c)

**Verdict: the logic is consistent and tested end to end (pipeline gate 183/183 on 2026-12-09, What-If and Safe
Zone agree at 0%); ready for the demo, not yet for production.** The gaps found and what was done:

| # | Gap | Done 2026-12-09 | Still open | Owner |
|---|---|---|---|---|
| 1 | Renewal linked by car, not by policy | renewals counted per policy (a fleet once); sold cars (owner's age does not step) are new business; one rule for steps 07, 09, 17 | the owner is matched by age, not a customer id; a previous-policy field would be exact | DBA |
| 2 | Motor renewal low (13.5%); price reaction scaled from a 90% reference renewal | flagged in decision pack A4 | manager confirms 13.5% against the company's own renewal report, and whether k stays on the 90% reference | manager |
| 3 | New business reacts to price like renewers | own setting `nb_price_reaction` (default 1.0 = as before; pack A4d) | the value (no quote data) | manager |
| 4 | New-business policy count from the renewers' average premium | from the new policies' own average premium (`nb_policy_count`), read by `NB Policies` and the Book Policies measures | — | — |
| 5 | Marine renewal 1.3%, FGA 4,863 policies | flagged in decision pack D6 | a reliable client link or a set rate | manager / DBA |
| 6 | Renewers' count carries the Forecast page's scaling (P1-10) | documented; the shares are unaffected | — | — |

Effect of the fixes on the 2026-12-09 run: 7 of 258 price decisions move by 1 point (Rent a Car and Commercial,
mostly the low case); the official alerts are unchanged (9); the Forecast page's premium moves to the total model
(above). Backups: `data/real/backups/p1_26_2026-12-09/`.

## 5. Where to check

- SQL: `sql/view_checks/02_policies_in_force.sql` → 421,394.
- DAX at 0%, motor only: `[Policies in force]` 421,394 (all books: 428,275 with FGA 4,863 and Marine 2,018);
  `[Policies Kept %]` and `[Customers Kept %]` 100%.
- Pipeline: `pipeline/17_renewal.py` (rates), `pipeline/07_forecast_seasonal.py` + `premium_drivers.py` (renewals
  and new business forecast), `pipeline/09_profit_optimizer.py` `evaluate()` (retention, book counts).
