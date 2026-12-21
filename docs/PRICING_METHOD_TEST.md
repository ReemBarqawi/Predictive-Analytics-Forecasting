# Pricing method test: GLM or flat, chosen per book by the data

Design and build, 2026-12-21. Code: `pipeline/book_method.py`, `pipeline/policy_test.py` (the shared test, moved out of
step 04), steps 04, 19, 24, `run_all.py`, `config.toml [pricing] method`. Run end to end on oracle 2026-12-21 (section 7).
Status: method rule chosen by Claude at the user's request; listed for the manager review at prototype end.

## 1. The question

Today the method is fixed by configuration:

- classes in `config.toml [data] motor_classes` → frequency/severity GLM (steps 04 → 02 → 03)
- every class in the other-lines extract → credibility loss-ratio rater (steps 20 → 21 → 24)

Another company's data can be the other way round: a large property book with thousands of claims a year, or a
small motor book. The method should follow the data, like every other choice in the pipeline.

## 2. What actually differs between the two methods

Both methods set a segment's **level** the same way in spirit: its own loss ratio blended by credibility (motor:
reserving × step 09's hierarchical credibility × trend, because `[pricing] expected_claims = "experience"`;
other lines: step 21's credible loss ratio). The GLM's level is thrown away on motor.

What the GLM adds is only the **split inside a segment**: which policies cost more than others. The other
lines split flat: every policy carries its class's loss ratio, so its expected claims are proportional to its
premium.

So the test does not compare two pricing methods. It asks, per book:

> Does a GLM share each segment's claims between its policies better than the flat split, by more than the
> noise of the test?

Step 04 already asks this for motor (plan H2 policy-level test and plan H4 strength, where strength 0 =
segment-only). The design generalises it to every book.

## 3. The test

**Books.** Motor, and each other-lines department (FGA, Marine, Medical here). The same unit step 09 prices
on its own (`BOOK`).

**Cut-offs.** As step 04: quarter-ends over the last `BACKTEST_YEARS` (5); scored on the latest
`WINDOW_TEST_CUTOFFS` (6) that have 12 months of actuals after them. A book whose data starts later simply has
fewer cut-offs.

**At each cut-off T**, using only data known at T:

1. Fit the frequency (Poisson, offset log exposure) and severity (Gamma) GLMs on the book's policies and
   matched claims, with the shared encoder (`glm_encoder.py`, `glm_levels = "data"`: shrinkage weighs each
   factor by its own noise).
2. Predict each policy's claim count and cost over (T, T + 12 months].
3. Give every segment its actual total, and share it out two ways:
   - **GLM split**: in proportion to the GLM's predicted cost, with the relativity strength the test chooses
     (0 to 1, as step 04)
   - **Flat split, the book's current method**: motor in proportion to car-years (as now); other lines in
     proportion to premium (the loss-ratio rater's own assumption)
4. Score both against each policy's actual claims: Poisson deviance on counts, Tweedie (p = 1.5) on cost;
   error = GLM deviance / flat deviance, counts and cost averaged. Below 1 = the GLM splits better.

A cut-off where a fit fails or does not converge scores as a failure (as the form test does now).

**Rule (the one-standard-error rule used everywhere else):**

- `glm` when the mean error is below 1 by more than its standard error across cut-offs, with no failed cut-off
- `flat` otherwise: the book is priced by the loss-ratio rater, which is also what a book with too few claims
  gets. No claim or policy count is typed: a thin book's errors are noisy, its standard error is wide, and the
  GLM cannot clear it

**Override.** `config.toml [pricing] method = { Motor = "auto", FGA = "auto" }`; a book left out is `"auto"`.
`"glm"` or `"flat"` forces it (the record still shows the test). Same pattern as `[training] window_years`.

## 4. Preparing each book for the GLM

The motor fit is unchanged. For the other lines, step 04 builds the same columns from step 20's kept rows:

| Need | Motor (now) | Other lines |
|---|---|---|
| Rows | `fact_policy.csv`, motor classes | `fact_line_policy.parquet`, rows without `EXCLUDE_REASON` |
| Exposure | car-years run to T, reporting-weighted | years of cover run to T, weighted by the department's reported share (`lines_development`) |
| Claims | matched claims, `ULTIMATE_CLAIM` | matched claims (`MATCH` not "unmatched"), incurred developed by the department's factor for their accident period; capped as `large_claims.py`, the excess spread as step 21 does |
| Factors | type, class, source, zone, sum-insured band (+ vehicle factors if kept) | type, class, source, zone (from office), sum-insured band |
| Sum-insured bands | fixed SAR bands (`01_prepare_real.py`) | per department, from the data: quintiles of its own sum insured (fixed motor bands mean nothing for a fire risk) |
| Segment | zone × class × type | zone × class × type |
| Window | chosen by step 04's window test | all history to the cut-off (too thin for a window test) |
| Columns | encoder's | encoder's, then linearly dependent columns dropped (QR): a policy type belongs to one class, so its columns add up to the class's |
| Iterations | statsmodels default (100) | 1,000: the lines' claims are very spread out (Gamma shape 0.1–0.3) and most severity fits stopped short at 100 |
| Tweedie power | from motor's severity GLM (step 04) | from the book's own severity GLM at its latest cut-off |
| Premium | — | full premium (commission added back on the loss basis), so the verdict is the same on both bases |

Unmatched claims cannot be placed on a policy, so the test uses matched claims only. The record shows the
book's match rate next to its verdict. Here, 176 of 2,886 other-lines claims (6%) are unmatched.

## 5. Outputs and what reads them

`fact_book_method.csv`: one row per book with BOOK, METHOD (glm / flat), ERROR, STD_ERROR, N_CUTOFFS,
FAILED_CUTOFFS, CLAIMS, MATCH_RATE, STRENGTH, SET_BY (test / config), REASON.

| Step | Change |
|---|---|
| 04 | runs the test for every book; writes `fact_book_method.csv`; for a `glm` book, also its window, factor, form and strength choices (the existing files, with a BOOK column) |
| 02, 03 | unchanged. Motor priced `flat` = step 04 marks strength 0 in `fact_glm_strength.csv`, and step 03 gives every policy its segment's rate per car-year |
| 24 | a `flat` book as now. A `glm` book: each segment × policy year keeps its claims and count (step 21's credible loss ratio × premium) and shares them between its policies by the book's GLM, fitted on all its data, at the chosen strength (`book_method.glm_split`; the same "level from experience, split from the model" as motor). If that fit fails, the book is priced flat that run, with a warning in the log |
| 05 / 07 / 09 / 11 / 13 | no change |
| 09 | no change: it reads the same pricing-book columns. With a GLM split, `risk_pct` varies inside a segment and the optimizer uses it |
| 19 | shows the verdict per book on the data-breaks page |

The level methods stay as they are: reserving × trend for motor, step 21 for the other lines. Whether those
should become one is a separate question (section 8).

## 6. Run order after the change

Step 20 has to run before step 04, because the test reads its kept rows:

1. 00 extract → 23 contract check → 01 prepare → **20 lines quality**
2. **04 backtest: method per book**, then window, factors, form and strength for the `glm` books
3. 02 fit (`glm` books) → 03 score
4. 14 reserving → 17 renewal → 11 → 05 → 07 → 08
5. 21 credible loss ratios → 22 → 24 pricing book (flat or GLM split) → 25
6. 09 optimizer (every book) → 10 → 27 → 12 → 15 → 26 → 19 → 13 gate → 18 → 16

For another company, nothing is typed per line: its books go through the same test, and its own data decides.

## 7. What it said on this data (2026-12-21 full oracle run, both bases)

| Book | Verdict | Error vs flat | Strength | Note |
|---|---|---|---|---|
| Motor | `glm` | 0.9974 ± 0.0001 | 0.6 | from step 04's latest backtest (12-21); same strength step 04 chose |
| FGA | `glm` | 0.9961 ± 0.0011 | 0.2 | the GLM as fitted (strength 1) is worse than flat on all 6 cut-offs (1.01–1.05); it wins only shrunk to 0.2. Its fit on all data does not converge, so step 24 prices it flat with a warning |
| Marine | `glm` | 0.6262 ± 0.1249 | 0.7 | inflated by Open Cover policies with a nominal premium of 1–2 SAR (sum insured 1): two of them with large claims make ~96% of the flat split's deviance at the 2023-12 cut-off. Without Open Covers: 0.9676 ± 0.0082 at 0.6, still `glm` |
| Medical Dept | `flat` | — | — | no claims |

Full run (`run_all.py --source oracle --skip-extract`, 5,352 s, exit 0): `fact_book_method.csv` holds the four rows
above (Tweedie power from the data: Motor 1.89, FGA 1.89, Marine 1.78); step 19's report lists each book's method;
step 24 priced Marine by its GLM and FGA flat with the warning; step 13 passed 178 of 178 checks on both bases.
Marine's policy loss ratios in `fact_line_policy_pricing.csv` (expected claims over charged premium) go from one value
per class to p10 0.50 / p50 1.18 / p90 3.54 (loss basis; combined 0.44 / 1.07 / 3.16). FGA stays one value per class.

**Findings for the next decision**
1. Open Covers carry a nominal premium; their real premium is declared elsewhere (certificates). The flat method gives
   them almost no expected claims today. That is a data question (where is the cover's premium?), not a model one.
2. The strength is chosen on the same cut-offs it is judged on, and quarterly cut-offs with a 12-month horizon overlap,
   so the standard error is optimistic, for motor too. FGA's win (0.4%, only at strength 0.2) is within what that
   optimism could produce.

## 8. For the manager review

- Marine runs on the GLM split (user's decision, 2026-12-21, no override), although its margin over flat comes
  mostly from Open Cover policies with a nominal premium. Where their real premium sits is open with the DBA.
- The rule itself (GLM only when it beats the flat split by more than one standard error) is a method choice,
  not a business threshold. Listed so she knows a line can change method between runs when its data grows.
- **A separate question, not in this design:** the two books set their level differently (motor: chain-ladder
  reserving, zone→segment credibility, trend; other lines: Bornhuetter-Ferguson / Cape Cod, class→department
  credibility, no trend, large claims capped and loaded). One level method for every book, tested the same way,
  would be the next step.
- The motor sum-insured bands are fixed SAR bands. The design makes the other lines' bands come from the data;
  motor's could follow.
