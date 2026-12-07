# Hand-written explanations per measure: (technical, business, conditions)
# Written from the exact DAX in the open model (DSS prediction, 2026-12-06). Nothing here replaces the formula.
E = {
"Admin Expense": (
 "Sums fact_segment_performance[ADMIN_EXPENSE]. When a policy year (or YEAR_ROLE) is filtered it is a plain SUM; otherwise SUMX iterates the classes in context and sums each class at its own [Today Year].",
 "Admin expense of the policies written in the year shown; with no year picked, each class's 'today' year.",
 "Classes whose [Today Year] is blank add nothing."),
"Alert Action": (
 "Returns text only when [Alert Severity] is not blank. SWITCH(TRUE()) picks: small book (MAX CRED_Z below dim_report_window[RELIABILITY_LOW]) -> manual review; improving trend ([Alert Trend Direction] = -1) -> monitor; else reprice at [Rec Price Change].",
 "The recommended action printed after 'Action:' on each alert card.",
 "Blank for segments without an alert. Price is formatted +0.00%."),
"Alert Evidence": (
 "When an alert exists, compares MAX fact_alert_basis[CRED_Z] with RELIABILITY_HIGH / RELIABILITY_LOW from dim_report_window to label High / Medium / Low, then adds the SUM of CLAIM_COUNT_L12 and [Current Year].",
 "The confidence line at the foot of each alert card: how much claims experience the alert rests on.",
 "Blank when there is no alert."),
"Alert Expense Ratio": (
 "DIVIDE of COMMISSION_L12 + ADMIN_L12 (fact_alert_basis) by [In-Year Premium].",
 "Expense share of earned premium over the latest 12 months, used to turn loss ratios into combined ratios for alerts.",
 "DIVIDE returns blank when premium is 0."),
"Alert Headline": (
 "When an alert exists: if [Current Flag] then 'Loss-making' (Today combined ratio > 100%) or 'Above target', followed by a trend phrase from [Alert Trend Direction]; otherwise 'Expected to go above target'.",
 "The short status at the top right of each alert card.",
 "Blank when there is no alert."),
"Alert Issue": (
 "Builds the 'Risk:' sentence from variables: [Today Combined Ratio], [In-Year Combined Ratio], prior year (actual minus [Alert Trend Pts]/100), [Expected Combined Ratio], [Target Combined Ratio Value], [Alert SAR Above Target], [Today Premium] and [In-Year Premium]. Amounts are formatted in M or K.",
 "Explains the alert in one paragraph: estimate vs target in SAR, actual so far vs the prior year, and next year's outlook with no price change.",
 "Blank when there is no alert. The word 'expenses' appears only when [Show Expenses] is TRUE. The gap clause depends on [Current Flag]; the outlook clause on [Future Flag]."),
"Alert Level": (
 "Evaluated only when exactly one fact_alert_basis row is in context. Adds INT([Current Flag]) + INT([Future Flag]). A low-credibility segment (CRED_Z below RELIABILITY_LOW) is capped at 1, and only if its own in-year combined ratio is above target.",
 "Alert strength per segment: 2 = Critical, 1 = Warning.",
 "Returns blank (no alert) when the level is 0 or when more than one segment is in context."),
"Alert Loss Ratio": (
 "DIVIDE of SUM fact_alert_basis[CLAIMS_L12] by [In-Year Premium].",
 "Actual loss ratio over the latest 12 months.",
 "Blank when premium is 0."),
"Alert Period": (
 "Text built from [Current Year], MAX WINDOW_START / WINDOW_END / DATA_CUTOFF of fact_alert_basis and [Target Combined Ratio Value].",
 "Header line of the alerts panel: which policies, which months, the target and the data cut-off.",
 "Blank when there is no alert."),
"Alert Prior Loss Ratio": (
 "DIVIDE of SUM CLAIMS_P12 by SUM EP_P12 (fact_alert_basis).",
 "Actual loss ratio of the 12 months before the latest 12.",
 "Blank when prior premium is 0."),
"Alert SAR Above Target": (
 "( [Today Combined Ratio] - [Target Combined Ratio Value] ) * [Today Premium], only when an alert exists.",
 "SAR amount by which costs exceed the target combined ratio; used in the alert text and to sort alerts.",
 "Can be negative (segment within target but flagged for the future)."),
"Alert Severity": (
 "SWITCH on [Alert Level]: 2 -> 'Critical', 1 -> 'Warning', otherwise blank.",
 "The severity label on each alert card. Segments without a label are not shown in the panel.",
 "'Watch' is not produced (per the measure description)."),
"Alert Sort": (
 "[Alert Level] * 1E12 + [Alert SAR Above Target] when an alert exists.",
 "Sort key for the panel: Critical first, then the largest SAR gap.",
 "Blank when there is no alert."),
"Alert Trend Direction": (
 "Takes [Alert Trend Pts] and MAX fact_alert_basis[TREND_SE_PTS]. If both exist and |trend| > 2 x band, returns SIGN(trend), else 0.",
 "Whether the segment is getting worse (+1), improving (-1) or within normal noise (0).",
 "0 when the trend or the noise band is missing."),
"Alert Trend Pts": (
 "( [Alert Loss Ratio] - [Alert Prior Loss Ratio] ) * 100 when SUM EP_P12 > 0.",
 "Change in actual loss ratio, latest 12 months vs the 12 before, in percentage points.",
 "Blank when there is no prior premium."),
"Chart Actual": (
 "Reads 'Chart View'[Metric] (default 'Claims'). Sums CLAIMS_EX_LARGE and FORECAST_PREMIUM for PERIOD_TYPE = 'actual', removing filters on FORECAST_HORIZON, HORIZON_LABEL and HORIZON_ORDER, and keeping only segments where [Forecast Segment In Scope] is TRUE. Returns claims, premium, or their ratio.",
 "The black 'actual' line of the chart, in the view picked with the Claims / Loss Ratio / Premium selector.",
 "Not affected by the Forecast window slicer (horizon filters removed). Large claims are the spread version (CLAIMS_EX_LARGE)."),
"Chart CI Lower": (
 "For PERIOD_TYPE = 'forecast' and FORECAST_HORIZON = '12M' (horizon label/order filters removed, segment scope kept): Claims view = SUM CLAIMS_P10_EX_LARGE + SUM LARGE_SPREAD; Premium view = SUM PREMIUM_P10.",
 "Lower edge (P10) of the model's forecast range drawn as a band on the chart.",
 "No value for the Loss Ratio view (SWITCH has no 'Loss Ratio' branch). Does not move with the plan sliders."),
"Chart CI Upper": (
 "Same as Chart CI Lower with P90 columns: CLAIMS_P90_EX_LARGE + LARGE_SPREAD, or PREMIUM_P90.",
 "Upper edge (P90) of the model's forecast range.",
 "No value for the Loss Ratio view. Does not move with the plan sliders."),
"Chart Forecast": (
 "For the 12M forecast rows in scope it sums premium P, claims C, renewals R and renewal claims CRraw (falls back to C x R/P). New business N = P - R. Plan premium = (R + N x (1 + growth)) x volume x (1 + price); plan claims = (CR + (C - CR) x (1 + growth)) x volume. Returns claims, premium or their ratio by 'Chart View'.",
 "The dashed forecast line. At 0% growth and 0% price change it equals the model's forecast; with plan inputs it shows the plan.",
 "Blank when there is no forecast premium. Uses the plan slicers in the control panel; the cards do not."),
"Chart Gap": (
 "( [Chart Label] + [Chart Target] ) / 2 when both exist.",
 "Positions the red gap label halfway between forecast and target; the label shows the gap in points.",
 "Only where [Chart Label] has a value and a target exists (Loss Ratio view)."),
"Chart Label": (
 "Finds the last actual month and the 12M forecast months (all filters on fact_forecast_seasonal removed). Returns [Chart Actual] on the last actual month and [Chart Forecast] on the middle and last forecast months.",
 "The grey value labels on the chart (e.g. 104.7%, 109.2%, 100.3%).",
 "Blank on every other month."),
"Chart Target": (
 "TRUE when 12M forecast rows exist for the month in scope; in the Loss Ratio view returns [Target Combined Ratio Value] - [Expense Ratio].",
 "The green dotted target line: the loss ratio that still meets the target combined ratio after expenses.",
 "Only in the Loss Ratio view and only on forecast months."),
"Chart Title": (
 "Takes the 12M forecast months, the plan inputs ([Plan New Business Growth Value], [Plan Price Change Value]) and builds text: for Loss Ratio the expected ratio vs target in points; for Premium / Claims the forecast-year total (plan total via SUMX of [Chart Forecast] when a plan is set, plus the model total).",
 "The chart subtitle sentence, e.g. 'Loss ratio expected to be 105.08% in 2025, 10.08 pts above the 95.00% target'.",
 "Falls back to 'Actual and Forecast' when there are no forecast months."),
"Claims Cost Last Year": (
 "Iterates in-scope SEGMENT_IDs. For each, finds the latest actual year ys <= [Current Year], shifts the forecast months back by 12 x (cy + 1 - ys) months with EDATE, and sums actual CLAIMS_EX_LARGE on those months via TREATAS.",
 "Actual claims of the same calendar months last year (large claims spread) - the comparison base for the claims card.",
 "A segment whose latest actual year is older than Current Year - 1 adds nothing."),
"Claims Cost Last Year With Large": (
 "Same logic as Claims Cost Last Year but sums FORECAST_CLAIMS (actual rows), i.e. large claims as they happened.",
 "Last year's claims including large claims at their actual amount.",
 "Same segment rule as Claims Cost Last Year."),
"Claims Cost Range": (
 "Formats [FC Claims Range Low] and [FC Claims Range High] in millions: 'x.xxM to y.yyM'.",
 "The 'Forecasting range' line on the Expected claims cost card.",
 "Blank unless both ends exist."),
"Claims Cost vs Last Year %": (
 "DIVIDE( [FC Total Claims] - [Claims Cost Last Year], [Claims Cost Last Year] ). Format string shows an up/down triangle.",
 "Change of expected claims vs the same months last year. Up is bad.",
 "Blank when last year is blank or 0."),
"Commission": (
 "Same pattern as Admin Expense on fact_segment_performance[COMMISSION_SUM].",
 "Commission of the policies written in the year shown (or each class's today year).",
 "Classes with no [Today Year] add nothing."),
"Current Flag": (
 "[Reliable Combined Ratio] > [Target Combined Ratio Value].",
 "Alert flag 1: the segment is currently above target.",
 "Boolean."),
"Current Year": (
 "MAX dim_report_window[CURRENT_YEAR].",
 "The latest complete year in the data; every 'current' figure refers to it.",
 "Single value from the report window table."),
"Expected Combined Ratio": (
 "[Expected Loss Ratio] + [Alert Expense Ratio].",
 "Next year's combined ratio with no price change.",
 "None."),
"Expected Loss Ratio": (
 "( [Reliable Combined Ratio] - [Alert Expense Ratio] ) * [Trend Factor].",
 "Next year's loss ratio with no price change: today's reliable loss ratio moved by the claims trend.",
 "Trend Factor is 1 for non-motor selections."),
"Expense Ratio": (
 "DIVIDE( [Expenses], [Written Premium] ).",
 "Commission plus admin as a share of written premium.",
 "Blank when premium is 0."),
"Expenses": (
 "[Commission] + [Admin Expense].",
 "Total expenses (commission and admin).",
 "None."),
"FC Avg Severity": (
 "DIVIDE( [FC Total Claims], [FC Claim Count] ).",
 "Expected average cost per claim in the forecast window.",
 "Blank when the claim count is blank or 0."),
"FC Claim Count": (
 "SUM FORECAST_CLAIM_COUNT for forecast rows of horizon [FC Horizon], horizon label/order filters removed, in-scope segments kept.",
 "Expected number of claims in the forecast window.",
 "Follows the Forecast window slicer through [FC Horizon]."),
"FC Claims Explain": (
 "Builds bullet lines with [FC Claim Count] and [FC Avg Severity] separated by UNICHAR(10), plus a pointer to Claims drivers.",
 "Tooltip of the Expected claims cost card: number of claims x cost per claim.",
 "Blank when [FC Total Claims] is blank; each line only when its value exists."),
"FC Claims Range High": (
 "Splits in-scope segments into motor ([Forecast Motor Segment]) and other lines. Motor: (claims ex large - large spread) x P90 of fact_forecast_total_miss[CLAIMS_EX] for horizon h, plus the large spread. Other lines: SUM CLAIMS_P90_EX_LARGE + LARGE_SPREAD. Adds both.",
 "Top (P90) of the expected claims cost range.",
 "Blank when the card is blank, or motor is in scope and no miss rows exist for the horizon."),
"FC Claims Range Low": (
 "Same as FC Claims Range High with the 0.1 percentile (P10) and CLAIMS_P10_EX_LARGE.",
 "Bottom (P10) of the expected claims cost range.",
 "Same blank rules as FC Claims Range High."),
"FC Horizon": (
 "SELECTEDVALUE fact_forecast_seasonal[FORECAST_HORIZON], default '12M'; 'ACTUAL' is mapped to '12M'.",
 "Which forecast window the cards use (3M, 6M, 12M), driven by the Forecast window slicer.",
 "Defaults to 12M when zero or several horizons are selected."),
"FC Large Claims Note": (
 "Compares [Claims Cost Last Year With Large] with [Claims Cost Last Year]; when they differ by 50,000 or more, returns a sentence with last year's claims (M) and loss ratio as they happened (divided by [Premium Last Year]).",
 "The yellow note under the cards explaining that last year is shown with large claims spread.",
 "Blank when the difference is under 50,000 or last year is blank."),
"FC Loss Ratio": (
 "DIVIDE( [FC Total Claims], [FC Total Premium], BLANK() ).",
 "Expected loss ratio of the forecast window (headline of the first card).",
 "Blank when premium is blank or 0."),
"FC Loss Ratio Explain": (
 "Bullet lines: claims (M), premium earned (M), and the SAR gap between them; adds 'Before commission/admin' when [Show Expenses] is TRUE, using [Incl Commission] and [Incl Admin].",
 "Tooltip of the Expected loss ratio card.",
 "Blank unless both premium and claims exist."),
"FC New Business Premium": (
 "SUM FORECAST_NEW_BUSINESS, forecast rows of horizon [FC Horizon], in-scope segments.",
 "Expected premium from new customers.",
 "Follows the Forecast window slicer."),
"FC Premium Explain": (
 "Lines for renewals ([FC Renewal Premium], share of motor), new business ([FC New Business Premium]), other lines (remainder if >= 50,000) and same months last year ([Premium Last Year]) with % change.",
 "Tooltip of the Expected premium card: how the premium forecast is built.",
 "Renewal / new lines only when the split exists; blank when [FC Total Premium] is blank."),
"FC Renewal Premium": (
 "SUM FORECAST_RENEWALS, forecast rows of horizon [FC Horizon], in-scope segments.",
 "Expected premium from renewing policies.",
 "Follows the Forecast window slicer."),
"FC Total Claims": (
 "SUM of the calculated column CLAIMS_EX_LARGE (= FORECAST_CLAIMS - CLAIMS_LARGE + LARGE_SPREAD) for PERIOD_TYPE = 'forecast' and FORECAST_HORIZON = [FC Horizon]; removes filters on HORIZON_LABEL / HORIZON_ORDER and keeps only in-scope segments.",
 "Expected claims cost of the forecast window, with large claims at their average (spread) level. Headline of the third card.",
 "Model description says 'all claims'; the formula uses the large-claims-spread column. Follows the Forecast window and class selection."),
"FC Total Premium": (
 "SUM FORECAST_PREMIUM, forecast rows of horizon [FC Horizon], horizon label/order filters removed, in-scope segments kept.",
 "Expected premium of the forecast window. Headline of the second card.",
 "Follows the Forecast window and class selection; not the plan sliders."),
"Forecast In Scope": (
 "Gets the motor classes (DISTINCT fact_earned_premium[CLASS_DESC], all filters removed) and the classes in context. TRUE when dim_business_class is not filtered or no motor class is excluded (EXCEPT is empty).",
 "Whether the selection covers the whole motor book the portfolio forecast is built on.",
 "Boolean."),
"Forecast Motor Segment": (
 "TRUE when the current SEGMENT_ID is 'PORTFOLIO' or one of the motor classes (from fact_earned_premium).",
 "Marks motor forecast rows, which use a different range method from the other lines.",
 "Boolean; needs one SEGMENT_ID in context."),
"Forecast Segment In Scope": (
 "For the current SEGMENT_ID: 'PORTFOLIO' -> [Forecast In Scope]; a motor class -> only when part of motor is selected and the class is picked; any other segment -> when its class is in dim_business_class's filter context.",
 "Decides which forecast rows count for the current class selection, so the portfolio and its classes are never double counted.",
 "Used inside FILTER(ALL(SEGMENT_ID)) by almost every forecast measure."),
"Forecast Year": (
 "MAX dim_report_window[FORECAST_YEAR].",
 "The year being predicted.",
 "Single value."),
"Future Flag": (
 "[Expected Combined Ratio] > [Target Combined Ratio Value] && [Alert Trend Direction] <> -1.",
 "Alert flag 2: next year is expected above target and results are not clearly improving.",
 "Boolean."),
"Growth Description": (
 "Base = actual FORECAST_PREMIUM of [Current Year] (in-scope segments); forecast = 12M forecast premium and renewals. Returns '<year> premium forecast: +x% vs <year> (renewals + new)'.",
 "Explanatory text in the hidden control panel: the model's premium growth and its renewal / new split.",
 "Falls back to 'Move the sliders to test your plan.' when either total is blank."),
"Growth Label": (
 "Reads the two plan inputs; returns 'Model forecast (no plan inputs)' at 0% / 0%, otherwise the plan values and, with a price change, the customer volume effect ([Plan Volume Factor] - 1).",
 "Summary of the plan inputs in the control panel.",
 "None."),
"In-Year Claims": (
 "SUM fact_alert_basis[CLAIMS_L12].",
 "Reported claims of the latest 12 months on the current year's policies.",
 "None."),
"In-Year Combined Ratio": (
 "DIVIDE( [In-Year Claims] + [In-Year Expenses], [In-Year Premium] ).",
 "Actual combined ratio so far.",
 "Blank when premium is 0."),
"In-Year Expenses": (
 "SUM COMMISSION_L12 + SUM ADMIN_L12 (fact_alert_basis).",
 "Actual expenses of the latest 12 months.",
 "None."),
"In-Year Premium": (
 "SUM fact_alert_basis[EP_L12].",
 "Premium earned in the latest 12 months by the current year's policies.",
 "None."),
"Incl Admin": (
 "CALCULATE( SUM fact_segment_performance[ADMIN_EXPENSE], REMOVEFILTERS() ) <> 0.",
 "TRUE when the data includes admin expense (company setting).",
 "Ignores every filter."),
"Incl Commission": (
 "CALCULATE( SUM fact_segment_performance[COMMISSION_SUM], REMOVEFILTERS() ) <> 0.",
 "TRUE when the data includes commission (company setting).",
 "Ignores every filter."),
"Line Indicated Change": (
 "Premium-weighted average of fact_line_pricing[INDICATED_CHANGE]: SUMX(change x PREMIUM) / SUMX of PREMIUM over rows with a change.",
 "Technical price indication for lines without a motor pricing model.",
 "Defined on table fact_line_pricing (not the measures table)."),
"Loss Ratio Last Year": (
 "DIVIDE( [Claims Cost Last Year], [Premium Last Year] ).",
 "Last year's loss ratio for the same months ('LR Last Year' on the first card).",
 "Blank when last year's premium is blank or 0."),
"Loss Ratio Range": (
 "Motor rows: (claims ex large - large spread) x P10/P90 of fact_forecast_total_miss[LOSS_RATIO_EX] + large spread. Other lines: LOSS_RATIO_P10/P90_EX_LARGE x premium + large spread. Sum divided by motor + lines premium; formatted 'x% to y%'.",
 "The 'Forecasting range' line on the Expected loss ratio card.",
 "Blank when the card is blank or motor has no miss rows for the horizon."),
"Loss Ratio vs Last Year pts": (
 "( [FC Loss Ratio] - [Loss Ratio Last Year] ) * 100 when both exist; format string adds an up/down triangle and 'pts'.",
 "Change of the expected loss ratio vs last year, in points. Up is bad.",
 "Blank if either value is blank."),
"Plan New Business Growth Value": (
 "SELECTEDVALUE 'Plan New Business Growth'[New business growth], default 0.",
 "The new-business growth plan input (control panel slicer).",
 "0 when nothing or several values are selected."),
"Plan Price Change Value": (
 "SELECTEDVALUE 'Plan Price Change'[Plan price change], default 0.",
 "The price-change plan input (control panel slicer).",
 "0 when nothing or several values are selected."),
"Plan Volume Factor": (
 "For case [Rec Case]: SUM fact_scenario_results[retained_exposure] at premium_change = plan price, divided by the same at premium_change = 0 (filters on premium_change replaced with FILTER(ALL(...)) tolerance 0.00001).",
 "Share of customers who still buy at the planned price, relative to no price change.",
 "1 when the price change is 0; DIVIDE alternate result is 1."),
"Premium Last Year": (
 "Same per-segment logic as Claims Cost Last Year, summing actual FORECAST_PREMIUM on the shifted months.",
 "Actual premium of the same calendar months last year ('Premium Last Year' on the second card).",
 "A segment with no actual year within one year of Current Year adds nothing."),
"Premium Range": (
 "Motor: in-scope motor forecast premium x P10/P90 of fact_forecast_total_miss[PREMIUM] for horizon h. Other lines: SUM PREMIUM_P10 / PREMIUM_P90. Added and formatted in millions.",
 "The 'Forecasting range' line on the Expected premium card.",
 "Blank when the card is blank or motor has no miss rows."),
"Premium vs Last Year %": (
 "DIVIDE( [FC Total Premium] - [Premium Last Year], [Premium Last Year] ).",
 "Change of expected premium vs the same months last year. Up is good.",
 "Blank when last year is blank or 0."),
"Rec Case": (
 "Returns a price-reaction case. Priority: a case picked on the page or a visual split by case -> selected dim_case case; a picked scenario -> that plan's case (one case for the selection, else 'base'); a Saved Scenarios link value ('SL Case') -> that value; else 'base'.",
 "Which customer price-reaction assumption (low / base / high) the price-based figures use.",
 "On the Forecast page none of these selections exist, so it evaluates to 'base' unless a filter arrives via URL or another page."),
"Rec Price Change": (
 "For case [Rec Case]: retained-exposure-weighted average of fact_optimal_scenarios[optimal_premium_change]. If [Rec Segments Priced] = 0, returns [Line Indicated Change] instead.",
 "The recommended price change quoted in the alert 'Action:' line.",
 "Falls back to the line pricing indication for lines with no optimizer result."),
"Rec Segments Priced": (
 "DISTINCTCOUNT fact_optimal_scenarios[segment_id] for case [Rec Case]; COALESCE to 0.",
 "How many segments in the selection have an optimizer price.",
 "0 instead of blank."),
"Reliable Combined Ratio": (
 "Per fact_alert_basis row: CRED_Z x own loss ratio + (1 - CRED_Z) x CLASS_LR_L12, weighted by EP_L12 and divided by [In-Year Premium]; plus the in-year expense ratio.",
 "Credibility-weighted combined ratio: small segments lean toward their class average.",
 "Blank when premium is 0."),
"Report Years Label": (
 "Concatenates [Current Year] and [Forecast Year] into one text.",
 "Header text 'Current year: 2024 | Predicting year: 2025'.",
 "None."),
"Selection Has Motor": (
 "NOT ISEMPTY of fact_lever_allocation rows with BOOK = 'Motor' in the current filter context.",
 "TRUE when the selection contains motor segments.",
 "Boolean."),
"Show Expenses": (
 "[Incl Commission] || [Incl Admin].",
 "TRUE when any expense is deducted; controls expense wording in texts.",
 "Boolean."),
"Target Combined Ratio Value": (
 "MAX dim_report_window[TARGET_COMBINED_RATIO].",
 "The one target combined ratio of the report (95.00% in the screenshot).",
 "Single value from the report window table."),
"Today Claims": (
 "SUMX over classes in context: [Ultimate Claims With Large] at that class's [Today Year].",
 "Expected ultimate claims of each class's 'today' year.",
 "Classes with blank Today Year add nothing."),
"Today Combined Ratio": (
 "DIVIDE( [Today Claims] + [Today Expenses], [Today Premium] ).",
 "Today's combined ratio per segment, used by the alert texts.",
 "Blank when premium is 0."),
"Today Expenses": (
 "SUMX over classes: [Expenses] at the class's [Today Year].",
 "Commission and admin of each class's today year.",
 "Classes with blank Today Year add nothing."),
"Today Premium": (
 "SUMX over classes: [Written Premium] at the class's [Today Year].",
 "Written premium of each class's today year.",
 "Classes with blank Today Year add nothing."),
"Today Year": (
 "MAXX over all dim_policy_year years between [Current Year] - 1 and [Current Year] that have earned premium in fact_segment_performance in the current context.",
 "Per class: the current year, or the year before when the current year has no usable data.",
 "Blank when neither year has premium."),
"Trend Factor": (
 "IF [Selection Has Motor] and dim_report_window[EXPECTED_CLAIMS] = 'experience' then MAX TREND_FACTOR, else 1.",
 "Expected change in claims per riyal of premium next year.",
 "1 for non-motor selections or model-based pricing."),
"Ultimate Claims With Large": (
 "Same year pattern as Admin Expense on fact_segment_performance[ULTIMATE_CLAIMS].",
 "Ultimate claims including large claims.",
 "Classes with blank Today Year add nothing."),
"WI Case Moved": (
 "ISFILTERED dim_case[case_label] || ISFILTERED dim_case[sensitivity_case].",
 "TRUE when a price-reaction case is picked.",
 "Boolean."),
"WI Plan Test": (
 "Picked scenario key; segments on the page via ALLSELECTED(fact_scenario_results[segment_id]); TRUE when a scenario is picked and it covers none of those segments.",
 "Detects a saved plan being tested on segments it does not cover.",
 "Boolean."),
"WI Scenario Picked": (
 "HASONEVALUE dim_scenario[SCENARIO_KEY].",
 "TRUE when exactly one saved scenario is selected.",
 "Boolean."),
"Written Premium": (
 "Same year pattern as Admin Expense on fact_segment_performance[EARNED_PREMIUM].",
 "Whole premium of the policies written in the year (or each class's today year).",
 "Column is named EARNED_PREMIUM but the model description defines it as written-year whole premium."),
}

# Column business descriptions that are stated in the model's own source material (M comments / model descriptions)
# are taken from metadata in the generator; nothing is added here.
