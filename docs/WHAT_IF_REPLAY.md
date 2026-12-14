# What-If page

Plan items P1-13 (two slider sections, stress table) and P1-14 (replay claims fixed), built 2026-11-29.
Mockup: `docs/mockups/page4_what_if.html` (real figures, both modes).

## Two slider sections

| Section | Sliders | Range | In replay |
|---|---|---|---|
| **1 Your decisions** | Price change | the engine's price grid (from the data, −39% to +41% on Oracle 2026-12-14; each step reads a computed row) | used |
| | Commission change | −100% to +100% | used |
| | Admin change | −50% to +100% | used |
| | New business growth (new) | −100% to +100% | not used |
| **2 Market and claims conditions** | Claim frequency trend | −50% to +50% | not used |
| | Claims inflation | −20% to +50% | not used |
| | Customers' price reaction | low / base / high (`dim_case`, config `[optimizer.sensitivity_cases]`) | used |

All sliders are what-if parameters, so a single-value slicer lets the user type any value in the range (1% steps).
Section 1 stays as set while section 2 moves.

**New business growth** scales the engine's new business at the chosen price (`nb_premium`, `nb_claims`,
`nb_expenses`): premium, claims, commission, admin and policies all grow by the same share. Its admin is
`nb_premium × admin rate / (1 + price)`, as step 09 sets it; its commission is its expenses less that admin.
The bridge has a step for it ("New business growth", step 6); the claims and expense slider steps apply to the
grown book, so the steps still add up to `WI Scn Profit`.

## Stress table

Rows: price reaction (low / base / high). Columns: claims lower (P10), claims as set, claims higher (P90).
Cell: `WI Stress Result` (tooltip `WI Stress Combined Ratio`). P10 and P90 are the Forecast page's range for 12-month
claims (`FC Claims Range Low` / `High`, the same numbers as the Expected claims cost card's range), taken as a ratio
of `FC Total Claims` and applied on top of the claims sliders. Nothing about the stress size is set by hand.

On Oracle (all segments, +5%): base −33.60M as set, +71.83M at P10, −202.14M at P90; the price reaction moves the
result by under 1M, because most of next year's book is new business.

## Replay last year (P1-14)

`WI Mode` = Replay last year recalculates each class's latest actual year (`Today Year`) with your decisions.

| Line | Replay value |
|---|---|
| Premium | actual premium × (1 + price) × k |
| Claims | actual claims × k (the claims sliders are not used: the claims happened) |
| Commission | actual commission × (1 + price) × k × (1 + commission change) |
| Admin | actual admin × (1 + admin change) |
| Policies kept | actual policies × k |

`k` = customers kept at the price vs no change, from the engine's retention curve for the selected price reaction
(`WI Scn Retention`; 1 for a class with no curve). Bridge: Actual result → Price and customers → Commission → Admin →
With your changes. With every decision at 0% the replay equals the actual result.

Demo defaults (decision pack D6, reset with the manager): customers who leave take their actual claims with them
(option B); admin does not fall when customers leave.

## Page layout in Power BI Desktop (to do by hand)

The model is done; the visuals need these changes (positions as in the mockup):

1. Left column, card **1 Your decisions**: heading text, a card with `WI Decisions Note`, then the price,
   commission, admin and **new** `WI New Business Growth[New business growth]` slicers (single value), each with
   `WI Lever Min` / `Max` cards filtered to its `WI Lever[Lever]`. Font colour of the growth slicer's value and
   header: fx `WI NB Growth Font Color`.
2. Card **2 Market and claims conditions**: heading, a card with `WI Market Note`, the frequency and inflation
   slicers (font colour fx `WI Market Font Color`), and a **new** single-select tile slicer on `dim_case[case_label]`
   (price reaction; Rec Case reads it, default Base).
3. Right column: the impact panel stays (`WI Impact HTML`); shrink the bridge to the left two thirds; add a matrix
   at the right: rows `dim_case[case_label]`, columns `WI Stress Claims[Claims case]`, value `WI Stress Result`,
   tooltip `WI Stress Combined Ratio`, title fx `WI Stress Title`, background colour by rules (green above 0,
   red below).
4. Check the Deneb bridge still reads `WI Bridge[Step Order]`: plan steps are now 1–13, replay 21, 22, 25, 26, 27.

## Model objects

- Tables: `WI New Business Growth`, `WI Stress Claims` (new); `WI Bridge` (plan steps 1–13, replay without claims
  steps), `WI Lever` (six sliders, `Section` column), wider ranges on the four expense and claims slider tables.
- Measures: `WI NB Growth Value`, `WI Scn NB Premium / Claims / Expenses / Admin / Commission` (hidden),
  `FC Claims Range Low / High` (`Claims Cost Range` now formats them), folder `04 What-If\Stress`
  (`WI Stress Claims Factor`, `WI Stress Result`, `WI Stress Combined Ratio`, `WI Stress Title`), `WI Market Note`,
  `WI Decisions Note`, `WI Market Font Color`, `WI NB Growth Font Color`.
- Changed: `WI Scn Premium / Claims / Commission / Admin Expense / Book Policies` (growth; claims × stress factor,
  1 outside the table), `WI Plan Bridge Value`, `WI Rp Claims`, `WI Rp Bridge Value`, `WI Lever Min / Max`,
  `WI Impact HTML Body`, `WI Replay HTML`.
- Checked on Oracle: bridge steps add up to `WI Scn Profit` (25 SAR rounding gap, as before), replay steps add up
  exactly, `Claims Cost Range` unchanged (311.70M to 598.95M).
