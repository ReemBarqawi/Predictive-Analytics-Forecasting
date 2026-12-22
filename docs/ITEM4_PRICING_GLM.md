# Item 4: Pricing GLM, how it works and what the review found

Written 2026-12-21 for review. Figures are from the full oracle run of 2026-12-21, data valued to 2024-12-31, loss
basis (the combined basis uses the same GLM files, see [RESULT_BASES.md](RESULT_BASES.md)).

**In one line:** the GLM does not set any segment's price level. Reserving × credibility × trend sets the level. The
GLM only decides how each segment's claims are split between its policies, and since 2026-12-21 a test decides per
book whether that split is better than a flat one ([PRICING_METHOD_TEST.md](PRICING_METHOD_TEST.md)).

## Contents

1. [Related documents](#1-related-documents)
2. [Code and settings](#2-code-and-settings)
3. [Inputs](#3-inputs)
4. [Exposure](#4-exposure)
5. [Step 04: backtest and the choices it makes](#5-step-04-backtest-and-the-choices-it-makes)
6. [Step 02: fitting the two GLMs](#6-step-02-fitting-the-two-glms)
7. [Step 03: pure premium per policy](#7-step-03-pure-premium-per-policy)
8. [Which method each book uses](#8-which-method-each-book-uses)
9. [How it feeds the next steps](#9-how-it-feeds-the-next-steps)
10. [In Power BI](#10-in-power-bi)
11. [Review findings](#11-review-findings)
12. [Open decisions](#12-open-decisions)

## 1. Related documents

Read these next to this one. Each line says what part of item 4 it covers.

| Document | What it covers for item 4 |
|---|---|
| [PRICING_METHOD_TEST.md](PRICING_METHOD_TEST.md) | GLM or flat per book (Motor, FGA, Marine, Medical): design, build, 12-21 results, Marine Open Cover finding |
| [MODEL_IMPROVEMENT_PLAN.md](MODEL_IMPROVEMENT_PLAN.md) | Section D "Pricing (frequency and severity GLMs)" and section H "Model review findings": the history of the GLM work (training window, prior claims, H1–H3) |
| [MANAGER_DECISION_PACK.md](MANAGER_DECISION_PACK.md) | A9 (GLM shares each segment's claims; LightGBM a reported challenger) and A11 (price model stays the GLM) |
| [MANAGER_ANSWERS_2026-12-21.md](MANAGER_ANSWERS_2026-12-21.md) | Manager's answer on A9: test GLM and LightGBM and choose the more accurate; our reply with the figures |
| [TASK_PLAN.md](TASK_PLAN.md) | Task 7: gender and nationality in pricing, needs a manager decision |
| [IMPROVEMENT_PLAN_V2.md](IMPROVEMENT_PLAN_V2.md) | P3-1: a price inside each segment from the GLM relativities |
| [CREDIBILITY.md](CREDIBILITY.md) | Credibility design; A/E against the GLM; how steps 03 and 04 stopped counting policies |
| [PRODUCT_RULES.md](PRODUCT_RULES.md) | No hard-coded assumptions: rating factors from `pricing_features()`, level rule for GLMs |
| [RESULT_BASES.md](RESULT_BASES.md) | Loss and combined bases: steps 04 and 02 run once and are copied to the other basis |
| [METRIC_STANDARD.md](METRIC_STANDARD.md) | Definitions of frequency, severity, pure premium and technical price |
| [OTHER_LINES_CHECKS.md](OTHER_LINES_CHECKS.md) | Step 20's checks on the other lines, which the per-book test uses |
| [MODEL_CLEANUP.md](MODEL_CLEANUP.md) | Power BI measures in the "02 Pricing" folder that were found unused |

Reports the run writes (open after a run):
[backtest_report.md](../data/real/bases/loss/reports/backtest_report.md),
[glm_refit_report.md](../data/real/bases/loss/reports/glm_refit_report.md),
[pure_premium_report.md](../data/real/bases/loss/reports/pure_premium_report.md),
[frequency_coefficients_v3.csv](../data/real/bases/loss/reports/frequency_coefficients_v3.csv),
[severity_coefficients_v3.csv](../data/real/bases/loss/reports/severity_coefficients_v3.csv),
[data_breaks_report.md](../data/real/reports/data_breaks_report.md) (lists each book's method).

## 2. Code and settings

The GLM is three steps, run in this order: **04 → 02 → 03**. Step 04 runs first because it chooses the settings 02
and 03 use.

| File | Role |
|---|---|
| [04_backtest.py](../pipeline/04_backtest.py) | Backtest; chooses window, factors, form, strength; tests challengers; writes each book's method |
| [02_glm_refit.py](../pipeline/02_glm_refit.py) | Fits the frequency and severity GLMs |
| [03_pure_premium.py](../pipeline/03_pure_premium.py) | Scores every motor policy-year |
| [glm_encoder.py](../pipeline/glm_encoder.py) | Shared encoding and shrinkage (`shrink`), so a model is always scored on the columns it was trained on |
| [exposure.py](../pipeline/exposure.py) | Cars, car-years, reporting-weighted exposure |
| [training_window.py](../pipeline/training_window.py) | One-standard-error rule for the training window |
| [policy_test.py](../pipeline/policy_test.py) | The policy-level test, strength choice and Tweedie power, shared by all books |
| [book_method.py](../pipeline/book_method.py) | GLM or flat per book; the other lines' GLM split used by step 24 |
| [challengers.py](../pipeline/challengers.py) | glum and LightGBM challengers |
| [settings.py](../pipeline/settings.py) | `GENERAL_RATING_FACTORS`, `pricing_features()`, `pricing_interactions()` |
| Tests: [test_glm_encoder.py](../tests/test_glm_encoder.py), [test_challengers.py](../tests/test_challengers.py) | |

Settings in [config.toml](../config.toml):

| Setting | Value | Effect |
|---|---|---|
| `[data] motor_classes` | Motor Private, Commercial, Rent a Car | the classes the motor GLM is fitted on |
| `[pricing] expected_claims` | `"experience"` | step 09 takes the level from reserving × credibility × trend, not from the GLM |
| (rating-factor levels) | from the data | a level keeps its own column if it has at least 1 claim, then shrinkage (the old `glm_levels = "counts"` 30-row rule was removed 2026-12-21, manager A12) |
| `[pricing] method` | `{}` | per-book override of the method test (`"auto"`, `"glm"`, `"flat"`); empty = the test decides |
| `[pricing] use_gender`, `use_nationality` | `false` | protected factors, off until the manager decides (task 7) |
| `[training] window_years` | `"auto"` | the backtest chooses the window; a number overrides it |

## 3. Inputs

| Input | From | Used for |
|---|---|---|
| `fact_policy.csv`, motor classes only | step 01 | one row per policy-year: dates, cars, car-years, rating factors, premium |
| `fact_claim.csv`, matched claims only | step 01 | claim count per policy-year; `ULTIMATE_CLAIM` is the severity target |
| Reported-count triangle | step 00 | share of each accident quarter's claims reported so far |
| Vehicle factors `VEHICLE_AGE_BAND`, `DRIVER_AGE_BAND`, `PRIOR_CLAIMS` | step 01 (`sql/vehicles.sql`) | used only if step 04 keeps them |

Rating factors: `POLICY_TYPE_DESC, CLASS_DESC, SOURCE_DESC, ZONE, SUM_INSURED_BAND`, plus the vehicle factors when
kept. Accident type is left out because it is not known when the price is quoted.

## 4. Exposure

- **CARS**: average cars on cover over the term (car-days ÷ policy days). No vehicle rows → class median, or 1.
- **CAR_YEARS** = CARS × policy years: what a price covers.
- **Fit exposure**: only car-years already run to the valuation end, each accident quarter's days scaled by the share of
  its claims reported so far. Exposure is scaled down to the claims seen; claims are not grossed up.
- This run: 1,825,314 car-years over the terms, 1,578,787 run to 2025-01-01, 1,521,252 after reporting delay.

## 5. Step 04: backtest and the choices it makes

**Cut-offs.** Quarter-ends over the last 5 years. At each cut-off the GLMs are refitted on data known then. Choices
are made on the latest 6 cut-offs with 12 months of actuals after them (2022-09-30 to 2023-12-31).

**The policy-level test.** Each segment (zone × class × type) gets its actual 12-month total. The test scores how well
the model splits that total between the segment's policies, against a flat split (by car-years for motor):

`error = ½ × (Poisson deviance of counts, model ÷ flat + Tweedie deviance of cost, model ÷ flat)`

Below 1 = the model ranks policies better than flat. The Tweedie power now comes from the data,
p = (α+2)/(α+1) with α the severity Gamma's shape: **1.887** this run (was a fixed 1.5). Gini and lift are logged
beside it. The level is ignored on purpose because it comes from reserving.

| Choice | Rule | Result 12-21 | Written to → read by |
|---|---|---|---|
| Training window (3, 5, 7 years, all) | longest window within one standard error of the best | **3 years** (1.001 vs all 1.008) | `fact_training_window.csv` → step 02 |
| Vehicle factors | kept if better by more than one standard error | **kept** (0.998 vs 1.001) | `fact_rating_factors.csv` → `pricing_features()` → 02, 03 |
| Form (main effects or + type × sum insured) | interaction kept if better by more than one standard error | **main effects** (interaction failed to fit on 6 of 6) | `fact_glm_form.csv` → 02 |
| Relativity strength (0 to 1) | 1.0 kept unless another value beats it by more than one standard error | **0.6** (0.9974 vs 0.9984 at 1.0) | `fact_glm_strength.csv` → 03 |
| Method per book | GLM if below flat by more than one standard error, no failed fits | Motor, FGA, Marine **GLM**; Medical **flat** | `fact_book_method.csv` → 03, 24, 19 |

**Challengers** (reported, pricing stays on the GLM, `fact_glm_challengers.csv`):
- glum: 0.9991, worse than the GLM on 6 of 6 cut-offs.
- **LightGBM: 0.9962 at strength 0.8, beats the GLM** (gain +0.0012 ± 0.0003, better on 6 of 6). See A9 in
  [MANAGER_ANSWERS_2026-12-21.md](MANAGER_ANSWERS_2026-12-21.md).

Other outputs: `fact_model_performance.csv` (error by horizon, GLM vs seasonal naive vs TimesFM),
`fact_glm_policy_test.csv`, `backtest_report.md`.

## 6. Step 02: fitting the two GLMs

**Training rows.** Policies starting inside the 3-year window, claims to the valuation end: 1,806,657 policy-years,
194,207 claims (observed rate 0.1277 claims per car-year).

**Encoding** ([glm_encoder.py](../pipeline/glm_encoder.py)): values read as text, missing = "Unknown"; reference level =
the level with most rows; one-hot columns, identical columns dropped; levels with no claims go to "Other".

**Frequency.** Poisson, log link: `log E[N] = β₀ + Σβ·x + log(fit car-years)`. In-sample bias −0.00%.

**Severity.** Gamma, log link, on `ULTIMATE_CLAIM > 0`: 188,614 claims, mean SAR 5,887, median SAR 3,221.
In-sample bias +0.02%.

**Shrinkage** (`glm_encoder.shrink`). Per factor: τ² = mean(β²) − mean(SE²), floored at 0; each level keeps
Z = τ² / (τ² + SE²) of its coefficient; the intercept is reset so fitted total = observed total.
Weight kept this run:

| Factor | Frequency | Severity |
|---|---|---|
| Policy type | 1.00 | 0.93 |
| Class | 1.00 | 0.83 |
| Source | 0.95 | **0.00** |
| Zone | 0.92 | **0.00** |
| Sum insured band | 1.00 | 0.91 |
| Vehicle age | 0.98 | 0.66 |
| Driver age | 1.00 | 0.94 |
| Prior claims | 1.00 | 0.96 |

**Main multipliers** (e^β, from the coefficient files): frequency Comprehensive ×2.70, Rent a Car ×1.79, prior claims
1+ ×1.54, sum insured >500k ×0.42; severity Comprehensive ×1.73.

**Outputs:** `frequency_glm.pkl`, `severity_glm.pkl` (coefficients, encoder, metadata), `model_metadata.json`,
the two `*_coefficients_v3.csv`, `glm_refit_report.md`.

## 7. Step 03: pure premium per policy

Step 03 first stops if the models' factors differ from `pricing_features()` (step 02 must be rerun). It then scores
every motor policy-year with exposure: **5,579,391 rows**, all years.

| Column | Formula |
|---|---|
| `freq_per_car` | GLM rate at exposure 1 |
| `expected_severity` | Gamma prediction |
| strength 0.6 | inside each segment, freq → freq^0.6 and sev → sev^0.6, then rescaled so the segment's count and cost are unchanged |
| `expected_frequency_per_year` | freq_per_car × CARS |
| `expected_frequency_period` | freq_per_car × CAR_YEARS |
| `pure_premium_per_year` | freq_per_year × severity |
| `pure_premium_period` | freq_period × severity |
| `pricing_adequacy_ratio` | charged premium ÷ pure_premium_period (blank when premium ≤ 0) |

This run: average pure premium SAR 733 a year against SAR 1,008 charged; portfolio adequacy 1.388.

**Outputs:** `fact_policy_pricing.csv` (input to everything downstream); `pricing_adequacy_by_segment.csv` and
`pure_premium_report.md` (report only, nothing reads them).

## 8. Which method each book uses

Since 2026-12-21 the method is chosen by a test, not by `motor_classes`. Full detail:
[PRICING_METHOD_TEST.md](PRICING_METHOD_TEST.md).

| Book | Method | Error vs flat | Strength | Note |
|---|---|---|---|---|
| Motor | GLM | 0.9974 ± 0.0001 | 0.6 | steps 02 → 03 as above |
| FGA | GLM, priced flat this run | 0.9961 ± 0.0011 | 0.2 | the fit on all data does not converge; step 24 falls back to flat with a warning |
| Marine | GLM | 0.6262 ± 0.1249 | 0.7 | gain mostly from Open Cover policies with 1–2 SAR premium; kept on GLM (user, 12-21) |
| Medical | flat | — | — | no claims |

The other lines keep their level from step 21's credibility loss-ratio rater; a GLM book only gets its split inside
each segment from the GLM (step 24, [book_method.py](../pipeline/book_method.py)).

## 9. How it feeds the next steps

| Step | Reads | Uses it for |
|---|---|---|
| [09 optimizer](../pipeline/09_profit_optimizer.py) (main user) | `expected_frequency_per_year`, `expected_severity`, `pure_premium_per_year` | With `expected_claims = "experience"`, each segment's GLM cost is rescaled to reserving ultimate LR × credibility × trend. The GLM sets only the split inside a segment and `risk_pct` (rank inside the segment, which drives the price reaction). Then technical premium = claims ÷ (1 − commission − admin − margin) |
| [05 segment results](../pipeline/05_segment_performance_by_year.py) | `pure_premium_period`, `expected_frequency_period` | side columns `MODEL_EXPECTED_CLAIMS / _COUNT`; reported claims come from reserving (step 14) |
| [07 forecast](../pipeline/07_forecast_seasonal.py) | same two | monthly claims shape for years not yet mature |
| [11 alerts basis](../pipeline/11_build_alerts.py) | `pure_premium_period` | model claims re-based per class by actual ÷ model |
| [13 reconcile](../pipeline/13_reconcile.py) | freq × sev × exposure | gate check against step 09's book (178 of 178 passed 12-21) |
| [24 other lines book](../pipeline/24_lines_pricing_book.py) | `fact_book_method.csv` | GLM split for GLM books, flat otherwise, in motor's layout |
| [12 report window](../pipeline/12_report_window.py) | 5 columns (year, zone, class, type, cancelled) | `fact_policy_pricing_report.csv` |

## 10. In Power BI

Checked read-only against the open **DSS prediction** model:

- `fact_policy_pricing` loads only the 5 report-window columns, for policy counts. No GLM figure is in it.
- `fact_segment_performance[MODEL_EXPECTED_CLAIMS / _COUNT]` are loaded but **no measure uses them**.
- `fact_optimal_scenarios[expected_frequency / expected_severity / expected_claims]` come from step 09. **[Rec Claims]**
  is the only measure that reaches the GLM, through those columns.
- `fact_model_performance` (the backtest) is **not in the clean model**.

So the GLM never shows on a page directly. It reaches the pages only through step 09's optimal prices and claims, as
the split inside each segment.

## 11. Review findings

Status: 1 and 2 **fixed in the code 2026-12-21** (figures in this document are from the run before the fix; the rerun's figures replace them when checked). 3 to 7 reported, not fixed.

1. **Shrinkage wipes out clear signals.** τ² is a plain average over a factor's levels, so one imprecise rare level
   pulls the whole factor to zero. This run, severity source and zone kept **0.00** of their effect (Brokers had
   z = −9.2 before shrinkage). **Fixed:** τ² is now the Paule–Mandel estimate, which weighs each level by its own
   precision ([glm_encoder.py](../pipeline/glm_encoder.py) `shrink`). Replayed on the saved severity fit: Brokers
   ×0.91 (keeps 98%), Agent ×0.99, Southern ×1.11, Western ×0.94, Northern ×0.99. Steps 04 and the other lines'
   GLM use the same function, so the strength and each book's method can move.
2. **Coefficient tables contradict themselves.** The z, p and significance columns, and "Significant at 5%" in
   `glm_refit_report.md`, are from before shrinkage, so rows show a zero coefficient marked `***`.
   **Fixed:** `glm_encoder.inference` gives the shrunk model's figures (SE × √Z, z = √Z × the old z, normal p);
   step 02's tables and counts use it. Tests: `Shrinkage` in [test_glm_encoder.py](../tests/test_glm_encoder.py).
3. **The GLM adds little over segment-only**: 0.26% better at strength 0.6, and LightGBM beats it on all 6 cut-offs.
   For the manager (A9).
4. **Sum insured is 89.9% "Unknown"** (5,018,378 of 5,579,391 policies). The band factor works on about 10% of the book.
5. **Out-of-date report text**, against [PRODUCT_RULES.md](PRODUCT_RULES.md): a typed v2/v3 table ("1.6% → 97.0%"),
   "synthetic" wording on real data, the old "300 policies" and "Full/Partial" rules, typed adequacy cut-offs
   (0.80 / 0.95 / 1.15 / 1.40), and overlapping top-5 lists. Report only; no number depends on them.
6. **Minor:** the `apply_strength` comment says step 09 applies the strength again (it doesn't); the interaction form has
   never fitted, so the form test has one real option; `test_glm_encoder.py: test_rare_and_missing_levels` fails
   because it expects the old `"counts"` rule.
7. **From the method test:** the strength is chosen on the same overlapping cut-offs it is judged on, so the standard
   error is optimistic for every book. FGA's 0.4% gain is within that.

## 12. Open decisions

| Decision | Who | Where it is tracked |
|---|---|---|
| GLM or LightGBM inside segments | manager | A9 in [MANAGER_DECISION_PACK.md](MANAGER_DECISION_PACK.md), reply in [MANAGER_ANSWERS_2026-12-21.md](MANAGER_ANSWERS_2026-12-21.md) |
| Gender and nationality as rating factors | manager | task 7 in [TASK_PLAN.md](TASK_PLAN.md) |
| Method rule per book (one standard error) | manager review at prototype end | section 8 of [PRICING_METHOD_TEST.md](PRICING_METHOD_TEST.md) |
| Marine Open Cover premium: where is the real premium? | DBA | [PRICING_METHOD_TEST.md](PRICING_METHOD_TEST.md) section 7 |
| Check the rerun after fixing findings 1 and 2 | you | this document, section 11 |
