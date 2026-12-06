# P1-4: year outlook chart (Forecast page)

Actual months to the as-of date, the forecast to December, then the whole next year, with a "Today" line and each
year's expected result and P10-P90 range above it. Data: `02_facts\fact_year_outlook_months.csv` (step 07, P1-12).
With the demo setting (`[report] as_of_date = "2024-12-31"`) it shows 2024 actual and the 2025 forecast; with a mid-year
extract it shows the current year as months actual + forecast.

## 1. Add the table (Power BI Desktop, `clean model.pbix`)

Home > Get data > Blank query > Advanced Editor, paste, name the query `fact_year_outlook_months`, Close & Apply.
(Added in Desktop, not through the model connection, so Power Query stays in step.)

```
let
    Source = Csv.Document(File.Contents(DataFolder & "02_facts\fact_year_outlook_months.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"Changed Type" = Table.TransformColumnTypes(#"Promoted Headers",{{"MONTH", type text}, {"EARNED_PREMIUM", type number}, {"CLAIMS_COST", type number}, {"CLAIM_COUNT", type number}, {"PERIOD_TYPE", type text}, {"YEAR", Int64.Type}, {"YEAR_PERIOD", type text}, {"YEAR_PREMIUM", type number}, {"YEAR_CLAIMS", type number}, {"YEAR_LOSS_RATIO", type number}, {"YEAR_CLAIMS_P10", type number}, {"YEAR_CLAIMS_P90", type number}, {"YEAR_LOSS_RATIO_P10", type number}, {"YEAR_LOSS_RATIO_P90", type number}, {"YEAR_MONTHS", Int64.Type}, {"YEAR_MONTHS_ACTUAL", Int64.Type}, {"AS_OF_DATE", type text}}, "en-US")
in
    #"Changed Type"
```

No relationship is needed: the chart reads this table only.

## 2. The chart (Deneb)

1. Insert a Deneb visual on the Forecast page (wide, about 900 x 320).
2. Add these fields of `fact_year_outlook_months`, and set each numeric one to **Don't summarize**: MONTH, EARNED_PREMIUM,
   CLAIMS_COST, PERIOD_TYPE, YEAR, YEAR_PERIOD, YEAR_PREMIUM, YEAR_CLAIMS, YEAR_LOSS_RATIO, YEAR_CLAIMS_P10, YEAR_CLAIMS_P90,
   YEAR_LOSS_RATIO_P10, YEAR_LOSS_RATIO_P90, YEAR_MONTHS_ACTUAL, AS_OF_DATE.
3. Edit > provider **Vega-Lite** > paste `powerbi\deneb\year_outlook.vl.json` > Apply.

## 3. Check

Figures of the 2026-12-02 run with premium after commission and no admin (`[business] premium_basis = "after_commission"`,
`include_admin = false`); a change of those settings changes them.
- 2024 header: premium 341.43M, claims 348.93M, loss ratio 102.20% (actual).
- 2025 header: premium 330.69M, claims 374.33M, loss ratio 113.20%, range claims 295.60M to 579.19M, loss ratio 72.97% to 161.45%.
- The Today line sits at 31 Dec 2024; 2025 lines are dashed.
- The dim_report_window table gets two new columns on refresh (AS_OF_DATE, MONTHS_KNOWN); nothing else changes.
