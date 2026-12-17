# Result bases: loss and combined (2026-12-16)

Every oracle run (`run_all.py --source oracle`) builds the results twice, once per basis, so a change of the
company's flags in `DSSCDE.DSS_CONFIG` needs **no pipeline run**.

| Basis | INCLUDE_COMMISSION | INCLUDE_GENERAL_EXPENSES | Premium | Costs | Ratio shown |
|---|---|---|---|---|---|
| `loss` | 0 | 0 | after commission | claims | Loss Ratio |
| `combined` | 1 | 1 | full | claims + commission + general expenses | Combined Ratio |

`GENERAL_EXPENSE_RATE` empty counts as 0: the combined basis then has commission as its only expense.
Mixed flags (one 1, one 0) stop the run and the switch: the manager's all-in or all-out rule.

## Folders

- `data/real/bases/loss/` and `data/real/bases/combined/`: each a full result set (02_facts, 03_dims, models, reports).
  `BASIS_READY.txt` in a basis folder = it passed the reconcile gate (step 13).
- `data/real/02_facts`, `03_dims`, ... (the folder Power BI reads): hard links to the files of the chosen basis.
  Links take no extra disk space. `data/real/ACTIVE_BASIS.txt` names the basis shown.

## Run order

1. Steps 0 and 23 (extract and its check), then the flags are read.
2. The chosen basis: every step; when its gate passes it is linked into the live folder.
3. The other basis: steps 4 and 2 (backtest, GLM refit: no premium in them) are copied from the chosen basis;
   every other step runs again. A partial run (`--only` / `--from`) runs the asked steps on both bases.
4. Steps 18 and 16 (results DB, alerts email) on the live folder, only when both bases passed.

## Flipping the flags

1. Update both flags in `DSSCDE.DSS_CONFIG` (and commit).
2. `python switch_basis.py` reads them from Oracle and links the matching basis (seconds).
3. Refresh Power BI.

A new `GENERAL_EXPENSE_RATE` value changes the numbers, so it needs a normal run, not a switch.

Run steps through `run_all.py`. A step started by hand without `AMAN_BASIS` writes to the live folder, which
changes the chosen basis's files in place.

## Claims are the same on both bases (2026-12-16)

Claims do not depend on how premium is shown. Methods that estimate claims per riyal of premium learn and apply
their rate on the **full** premium (premium + commission) on both bases (`pipeline/basis_premium.py`):

| Step | What runs on full premium | What is shown on the basis |
|---|---|---|
| 01 | `fact_earned_premium.EARNED_FULL_PREMIUM` (earned like `EARNED_PREMIUM`) | `EARNED_PREMIUM` |
| 14 | Cape Cod rate (ELR / ECR are per riyal of full premium) | `WRITTEN_PREMIUM` in fact_claims_ultimate / _large |
| 07 | the whole forecast (premium and claims) | premium columns of the seasonal, class, year-outlook, renewal and new-business files |
| 22 + `lines_development.develop` | the other lines' expected rates and loss-ratio forecast | `PREMIUM`, `fact_line_forecast` premium |
| 24 | claim count = full premium x ECR | |

Shown premium = full premium x K, K = after-commission / full premium of the written policies: each month its own K
for history, the last 12 months to the report's as-of date for the forecast. Before this rule the loss basis learnt
on after-commission premium; commission rose after 2023 (3.6% -> 4.9% in 2024), so its claims came out 2.48M lower.
