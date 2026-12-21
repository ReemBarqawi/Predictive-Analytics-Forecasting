# Plan: claims net of recovery on every page (P1-11)

Status: **switched on 2026-12-08** (`[claims] basis = "net_of_recovery"`), after the user approved the Oracle trial (`data/trial_recovery`, gate 165/165, `reports/gross_vs_net.md`). Live run the same day: gate 165/165, identical to the trial; gross backup in `data/real/backups/recovery_gross_2026-12-08`. Power BI done the same day (section 8). Still open: DBA question on recoveries above their claim (13.85M capped). Plan written 2026-11-26. Requested by the user after the manager gave the claims formula:

> Total Claims Amount = Paid + Outstanding + IBNR − Recovery

IBNR stays the reserving estimate (step 14, Bornhuetter-Ferguson), the user's choice. Today only the Claims drivers
current-year card deducts recovery; every other figure, the forecast and the prices are gross of recovery.

## 1. What the data has

| Source | Recovery data | Amount |
|---|---|---|
| Motor claims (`sql/claims.sql`, `RECOVERY_AMT` per claim) | every claim, every year | 2022 onwards: 56.63M |
| Other lines (`sql/lines_claims.sql`) | per claim | FGA 0.95M, Marine 1.15M (all years) |
| Claim triangles (`claims_dev_*`, `lines_claims_dev_*`) | **none**: the triangles are gross | – |
| Recovery dates | **none**: only the amount received so far | – |

Motor, recovered so far as a share of the policy year's claims:

| Policy year | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | **2024** |
|---|---|---|---|---|---|---|---|---|---|
| Recovered / claims | 10.88% | 6.52% | 8.64% | 6.32% | 4.65% | 5.94% | 6.16% | 4.43% | **2.42%** |

Years before 2016 recovered 15–27%. **Recoveries keep arriving for years**: 2024 has 2.42% so far, while the
mature recent years ended near 5–6%.

Data points to check with the DBA:
- 4,359 motor claims recovered more than their claim amount (median claim 3,842, median recovery 5,879; 4,226 still open).
  Is the claim amount there already net of recovery, or is the recovery for another party's damage?
- Is `TOTAL_EST` gross of recovery? (The method assumes yes.)
- Can recovery dates be extracted (the payment table has dates for payments; recoveries may sit there too)? With
  dates, recoveries could be developed like claims instead of estimated from mature years.

## 2. The decision (user's recommendation to the manager, 2026-11-26)

**Option A, received only**, the manager's formula as written: each year's claims are reduced by the recovery received
so far. Option B (received + expected still to come, estimated from mature years) was offered and not chosen; it stays
possible later through the same setting.

What A means in the figures, so nobody is surprised:
- 2024: 477.65M − 3.85M = **473.80M** (0.81%). Mature years lose more (2022: 6.16%), so recent years look a little worse
  than older ones until their recoveries arrive.
- The forecast year has nothing received yet, so its claims are not reduced.
- To keep the forecast's trend from reading late recoveries as rising claims, the forecast is still **trained on gross
  claims** (step 7 below).

## 3. How (option A)

1. **Setting.** `config.toml [claims] basis = "gross" | "net_of_recovery"` (default `gross`, so nothing changes until it
   is switched) and `[claims] recovery = "received"` (`"expected"` kept for option B later). Same pattern as `premium_basis`.
2. **Where recovery is taken off.** After the claims are developed (the triangles are gross, so IBNR stays gross):
   `Total Claims Amount = Paid + Outstanding + IBNR − Recovery received`, per claim summed to segment × policy year.
3. **Step 14 (motor) and lines_development (other lines).** Write `RECOVERY_RECEIVED` and `ULTIMATE_CLAIMS_NET` beside
   `ULTIMATE_CLAIMS` (gross stays as a column).
4. **Steps 05 and 21** (segment results): `ULTIMATE_CLAIMS` becomes the net figure when the basis is net; gross stays a
   column for the claims page.
5. **Recovery above the claim.** 4,359 motor claims recovered more than their amount. Until the DBA explains them, a
   claim's recovery is capped at its own amount so no claim turns negative (reported in the gate, not hidden).
6. **Large claims.** Caps and the rolling five-year spread stay on gross amounts (`large_claims.py`).
7. **Forecast (07, 22).** Trained and backtested on gross history as today; the forecast year has no recovery received,
   so it is shown gross. The Forecast page's "last year" comparison uses net, with a note.
8. **GLMs and pricing (02, 03, 09).** Relativities stay gross; step 09 rescales to the reserving totals, so the current
   year's net claims reach the prices. Effect is small (about 0.8% of 2024 claims).
9. **Alerts (11, 15, 25).** Read the net claims for past and current years.
10. **Power BI.** One `Recovery` measure; page 2's detail card, the Forecast page's last-year cards and the Claims drivers
    page use net with a "Recovery" row, the same formula as the current-year card.
11. **Gate (13).** New checks: net = gross − recovery per segment and year; recovery never above gross after the cap;
    the count and amount of capped recoveries; the Forecast page, page 2 and the pricing book agree.

## 4. Testing before it goes live

- Fast tests: net = gross − recovery, the cap on recovery above a claim, a line with no recoveries.
- Trial run on Oracle into a separate folder (as for the premium-basis trial), full chain, gate must pass.
- Backtest: unchanged, since the forecast stays trained on gross claims; the gate must still pass.
- Show the user the size of the change before it goes live: claims, loss ratios, recommended prices, alerts.

## 5. Expected size

Current year: claims fall by **0.81%** (3.85M of 477.65M); past years by 4–6% (2020–2023) and more for older years.
Recommended prices move a little; the forecast year is unchanged.

## 6. Effort and order

| Step | Effort |
|---|---|
| Manager confirms A, DBA questions | – |
| Setting, recovery sums and cap + tests | S |
| Steps 14, 20/lines_development, 05, 21 | M |
| Forecast 07, 22; alerts 11, 15, 25 | M |
| Gate checks, trial run, comparison | M |
| Power BI measures and cards | S |

About one week of work after the decision. Nothing is switched on until the trial is shown and approved.

## 7. Result (2026-12-08, Oracle, live)

| | Gross | Net of recovery |
|---|---|---|
| Motor 2024 claims | 348.93M | 345.14M (recovery 3.79M, 1.09%) |
| Motor 2024 result | -7.50M | -3.71M |
| Motor prices, base case | 388.00M, profit 24.39M, CR 93.71% | no price moved; profit 28.31M, CR 92.70% |
| Motor prices, low case | | 6 of 86 prices moved |
| Other lines indicated change | | largest move Marine Cargo -24.95% -> -26.25% |
| Official alerts | 1 Critical, 9 Warning | 0 Critical, 9 Warning |
| Motor forecast, next 12 months | claims 374.33M | 370.26M (premium unchanged 330.69M) |

Differs from step 7 of section 3: the forecast **year** is net too (-1.09%), because the experience basis sets it from
step 05's yearly results, which are net. The models still learn from gross history; only the level follows the formula.

## 8. Power BI (2026-12-08)

- `fact_segment_performance` query loads `RECOVERY_RECEIVED` (one line added to `Types` in Desktop by the user; the
  pipeline always writes the column, 0 on a gross basis).
- `Recoveries` reads it (capped at each claim, every year) instead of `fact_claim[RECOVERY_AMT]` (uncapped, current year only).
- `Claims Still To Come` (IBNR) = Ultimate (net) + Recoveries - Reported (gross).
- `CD Current HTML`: IBNR = c + rc - rp, Total Claims Amount = c (no second deduction).
- `UW_CostBuildUp`: Paid, Outstanding, IBNR, Recovery (negative), Total Claims Amount; `UW Cost Component Value` follows.
- `Final Claims Explain`: "Total Claims Amount = paid + outstanding + IBNR - recovery".
- Checked: Paid + Outstanding + IBNR - Recovery = Total to the riyal; 2022 IBNR 19.84M = step 14's 582.99M - 563.15M.
  Backup: `data/real/backups/recovery_powerbi_2026-12-08`.

## 9. Expected claims breakdown in the cards (2026-12-09)

User's scope: only next year's (expected) claims get a breakdown; the current year's Paid / Outstanding / IBNR /
Recovery stays on the Claims drivers page. Next year's claims start from this year's claims after recovery (forecast:
this year's claims per premium x trend; prices: reliable results x trend), so they carry the current year's recovery
rate: `Recovery Rate` = recovery / claims before recovery for the current year, in the same selection (1.05% for all
lines, 2024). Before recovery = expected / (1 - rate); Recovery = before - expected.

- Tooltips: `FC Claims Explain` (Forecast card) and the new `Exp Claims Explain` (Expected claims cost card): before
  recovery, recovery at this year's rate, expected claims, number and cost of claims, the trend.
- HTML cards, two rows under the claims row (current-year column a dash, as for Renewals / New business): `Exp Detail
  Card HTML`, `Rec KPI Card HTML`, `WI Impact HTML Body`, `Safe Zone Card HTML Body`.
- `CD Forecast HTML`: "Before recovery" corrected to "After recovery at this year's rate".
- Checked: 391.93M - 4.12M = 387.81M (expected profitability), 388.78M - 4.09M = 384.70M (forecast).
  Backup and scripts: `data/real/backups/claims_breakdown_2026-12-09`.
