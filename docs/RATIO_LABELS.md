# Ratio labels: Loss Ratio or Combined Ratio

How the report decides which ratio it shows, and the rule for editing any product page so it follows the company's
setting instead of saying "Combined Ratio" / "CR" in fixed text. Written 2026-12-17, after the Portfolio Plan page
(P1) was switched over; the other pages still need the same work.

## 1. Where the choice comes from

Two company flags in Oracle `DSSCDE.DSS_CONFIG` (all in or all out; a mix stops the run):

| Flags | Basis | Premium | Expenses in the ratio | Ratio name |
|---|---|---|---|---|
| `INCLUDE_COMMISSION = 0`, `INCLUDE_GENERAL_EXPENSES = 0` | `loss` | after commission | none | **Loss Ratio** = claims ÷ premium |
| both `= 1` | `combined` | full (before commission) | commission + general expenses (`GENERAL_EXPENSE_RATE`, empty = 0) | **Combined Ratio** = (claims + expenses) ÷ premium |

- The pipeline builds both bases on every oracle run (`docs/RESULT_BASES.md`).
- `switch_basis.py` points the report at the basis the flags choose. After that, a Power BI refresh switches every number and label. No pipeline rerun is needed.
- Claims are identical on both bases. Only premium and expenses differ.

Step 12 writes the flags into `dim_report_window.csv`, the one row the report reads:

- `PREMIUM_BASIS`: `after_commission` (loss) or `before_commission` (combined).
- `INCLUDE_ADMIN`: `False` (loss) or `True` (combined).
- `TARGET_COMBINED_RATIO`: the target. The column name is historical: on the loss basis it is the loss-ratio target.

## 2. The one rule in the model

Every label comes from one measure. Never test the flags anywhere else:

```dax
PP Ratio Name =
VAR basis = SELECTEDVALUE ( dim_report_window[PREMIUM_BASIS] )
VAR adm = SELECTEDVALUE ( dim_report_window[INCLUDE_ADMIN] )
VAR withExpenses = basis = "before_commission" || UPPER ( adm ) = "TRUE"
RETURN IF ( withExpenses, "Combined Ratio", "Loss Ratio" )
```

Built on it (folder `15 Portfolio Plan`), as examples to copy:

| Measure | Expression | Shows |
|---|---|---|
| `PP Title Today` | `"Today's " & [PP Ratio Name]` | Today's Loss Ratio |
| `PP Title With Plan` | `[PP Ratio Name] & " With Your Plan"` | Loss Ratio With Your Plan |
| `PP Title Target` | `"Target " & [PP Ratio Name]` | Target Loss Ratio |
| `PP Ratio Formula` | `IF ( [PP Ratio Name] = "Combined Ratio", "Combined Ratio = (Claims + expenses) ÷ premium", "Loss Ratio = Claims ÷ premium" )` | the formula line |

Done 2026-12-17: the rule now lives in `Ratio Name` (folder `00 Ratio Labels`), with `Ratio Short` =
`IF ( [Ratio Name] = "Combined Ratio", "CR", "LR" )` for tight spaces. `PP Ratio Name` is now just `[Ratio Name]`.
Every page uses these two.

## 3. The numbers need no change

- The ratio measures are named "...Combined Ratio" for history (`PP Combined Ratio`, `SZ Plan Combined Ratio`, `Expected Combined Ratio` and others). They already compute (claims + expenses) ÷ premium.
- On the loss basis, expenses are 0 and premium is after commission, so the same measure gives the loss ratio. Do not add IF branches to the maths.
- Only the **text** a user reads must change. Measure names can stay; rename them only if a name shows on a page (for example a field used as a column header with no display name set).

## 4. How to edit a page (removing fixed "CR" / "Combined Ratio")

For each page, check these four places:

1. **Visual titles, subtitles and card labels.** Use the fx button with a title measure such as `[Ratio Name] & " vs Target"`. If the fx field list is empty (the Desktop RS Sept 2026 bug), use the Tooltips well first, as on P1.
2. **Axis, legend and column display names.** A field renamed to "Combined Ratio" in a visual keeps that text. Use a title measure, or change the display name to neutral text ("Ratio").
3. **HTML/text measures** that build sentences, for example `"Combined ratio " & FORMAT(...)`. Replace the fixed words with `[Ratio Name]` (lower case: `LOWER ( [Ratio Name] )`) or `[Ratio Short]`.
4. **Deneb specs** (`powerbi/deneb/*.vega.json`). Pass the name in as a field (add `Ratio Name` to the visual's values) and use it in the text marks instead of a fixed string.

Words that also need the basis:
- "expenses" lines and expense-ratio rows hide or show "no expenses on this basis" when the name is Loss Ratio.
- "premium" means after commission on the loss basis. Say so in notes and tooltips where it matters.

## 5. Where fixed wording is today

From the open Desktop model on 2026-12-17: 52 measures contain "Combined Ratio", "Loss Ratio" or a basis flag, by folder:

| Folder | Measures to check |
|---|---|
| 00 Outlook | done 2026-12-17 (`powerbi/outlook/build_cards.py`): cards 1–2 always show the loss ratio; the underwriting result has a hover box with its formula (with or without commission and expenses); the combined ratio gauge (with its own hover formula) shows only on the combined basis; card 3 wording follows `Ratio Name` |
| Forecast page | done 2026-12-17: only `Alert Period` (alerts panel) had fixed text, now "target " & LOWER ( [Ratio Name] ). The page's loss ratio is a true claims ÷ premium on both bases, so it stays "loss ratio" (same rule as Outlook) |
| Alerts panel (Deneb) | restyled 2026-12-17: rows Actual so far / Estimated / Expected / Reliability / Action from the new measure `Alert Rows` (ratio word from `Ratio Name`); spec `powerbi/deneb/management_alerts.vega.json` |
| 03 Forecast | Chart Title, Chart Actual/Forecast/Target, Loss Ratio Range, Loss Ratio vs Last Year pts, FC Large Claims Note, MR How Card HTML, MR Method HTML, Tip Recorded |
| 04 What-If | done 2026-12-17 (`powerbi/whatif/`): WI Impact HTML Body and WI Replay HTML show the loss ratio always, "Commission + general expenses" and Combined ratio only on the combined basis. Bridge steps for commission/expenses are 0 (hidden) on the loss basis, so the chart needs no change |
| 05 Safe Zone | done 2026-12-17: Safe Zone Card HTML Body (`powerbi/safezone/`) loss ratio always, "Commission + general expenses" and Combined ratio rows only on the combined basis, target rule says "[ratio] within x% target". Map `powerbi/deneb/safe_zone_map.vega.json` reads the field `Ratio Name` (subtitle, legend, tooltips); falls back to "Combined ratio" without it. SZ Target Price Change, SZ Plan Combined Ratio: maths only |
| 10 Path to Profitability | PTP Gap CR, PTP Glide CR, Glide After Actions CR, PTP Scale Factor, PTP * Net |
| 11 Price Recommendation | Rec KPI Card HTML done 2026-12-17 (`powerbi/optimal/rec_kpi_card.dax`): loss ratio always (bold band on the loss basis); "Commission + general expenses" and Combined ratio rows only on the combined basis. Curve Status Label, Rec Stopped By: maths only (no ratio name in their text) |
| 12 Management Alerts | Alert Headline / Issue / Level / Period / Severity / Trend Pts, Alert SAR Above Target, Current/Future Flag, Expected Combined/Loss Ratio |
| 13 Performance Grid | Exp Detail Card HTML done 2026-12-17 (`powerbi/deneb/exp_detail_card.dax`): loss ratio always; combined ratio and Commission / General expenses rows (with % of premium) only on the combined basis. Region chart (`Exp Result`) already deducts expenses, 0 on the loss basis. Still to check: Perf Status |
| 15 Portfolio Plan | done (P1); PP Seg ... measures are maths only |
| Other lines | Line Indication Card HTML |

- Some of these hits are maths, not text: they use the words only inside a measure name. Check each before changing it.
- The page layout (`powerbi/report/layout.json`) has about 100 more fixed "Combined Ratio" / "CR" strings in titles and display names. List them with:

```powershell
Select-String -Path powerbi\report\layout.json -Pattern 'Combined Ratio|\bCR\b' | Measure-Object
```

The pipeline also writes text that the report shows, and some of it is fixed:
- alert wording (steps 15, 16)
- lines pricing text (step 21)
- lever text (step 06)

Those should read the basis via `settings.premium_after_commission()` / `include_admin()`.

## 6. How to test a page

1. With the flags at 0, check every title and sentence on the page says Loss Ratio (or LR) and shows no expense lines.
2. Set the flags to 1 in Oracle, then run `.venv\Scripts\python.exe switch_basis.py` and refresh. Every label should say Combined Ratio and the expense lines should return.
3. Set the flags back, run `switch_basis.py` and refresh again.

Rules that still apply:
- Two decimals everywhere.
- Never change M or storage mode via XMLA.
- Desktop edits need Ctrl+S.
