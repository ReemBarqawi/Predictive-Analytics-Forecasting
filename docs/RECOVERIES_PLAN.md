# Plan: claims net of recovery on every page (P1-11)

Status: **plan only, nothing changed yet** (2026-11-26). Requested by the user after the manager gave the claims formula:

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
6. **Large claims.** Caps and the five-year spread stay on gross amounts (`large_claims.py`).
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
