let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"SEGMENT_ID", type text}, {"MONTH_DATE", type date}, {"FORECAST_HORIZON", type text}, {"PERIOD_TYPE", type text}, {"FORECAST_CLAIMS", type number}, {"FORECAST_PREMIUM", type number}, {"FORECAST_LOSS_RATIO", type number}, {"CLAIMS_P10", type number}, {"CLAIMS_P90", type number}, {"PREMIUM_P10", type number}, {"PREMIUM_P90", type number}, {"FORECAST_CLAIM_COUNT", type number}, {"FORECAST_AVG_SEVERITY", type number}, {"SEASONAL_INDEX", type number}, {"MODEL_TYPE", type text}, {"MODEL_WAPE", type number}, {"BIAS_CORRECTION", type number}, {"LOSS_RATIO_P10", type number}, {"LOSS_RATIO_P90", type number}, {"FORECAST_RENEWALS", type number}, {"FORECAST_NEW_BUSINESS", type number}, {"FORECAST_RENEWAL_CLAIMS", type number}, {"CLAIMS_LARGE", type number}, {"LARGE_SPREAD", type number}, {"CLAIMS_P10_EX_LARGE", type number}, {"CLAIMS_P90_EX_LARGE", type number}, {"LOSS_RATIO_P10_EX_LARGE", type number}, {"LOSS_RATIO_P90_EX_LARGE", type number}},
    Names = List.Transform(Types, each _{0}),
    Read = (file as text) => Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(file), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), Names, MissingField.Error),
    Exists = (file as text) => not (try Binary.Length(DataFile(file)))[HasError],
    // Motor: SEGMENT_ID = PORTFOLIO (step 07). Other lines: one SEGMENT_ID per class (step 22); empty when the file is absent
    Motor = Read("02_facts\fact_forecast_seasonal.csv"),
    LinesFile = "02_facts\fact_line_forecast.csv",
    Lines = if Exists(LinesFile) then Read(LinesFile) else #table(Names, {}),
    // Part of motor: one SEGMENT_ID per motor class (step 07), used only when the page shows part of motor
    ClassFile = "02_facts\fact_forecast_motor_class.csv",
    MotorClasses = if Exists(ClassFile) then Read(ClassFile) else #table(Names, {}),
    #"Changed Type" = Table.TransformColumnTypes(Table.Combine({Motor, Lines, MotorClasses}), Types, "en-US"),
    // Report window read here, not from the dim_report_window query: Report Server's privacy check (formula firewall) stops a query that opens a file and also uses another query
    Window = Table.TransformColumnTypes(Table.PromoteHeaders(Csv.Document(DataFile("03_dims\dim_report_window.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), {{"FIRST_YEAR", Int64.Type}, {"CURRENT_YEAR", Int64.Type}}, "en-US"){0},
    #"Report Years" = Table.SelectRows(#"Changed Type", each Date.Year([MONTH_DATE]) >= Window[FIRST_YEAR])
,
    // Forecast window order for the slicer: 3 months, 6 months, full year (actual months 0)
    Ordered = Table.AddColumn(#"Report Years", "HORIZON_ORDER", each if [FORECAST_HORIZON] = "3M" then 1 else if [FORECAST_HORIZON] = "6M" then 2 else if [FORECAST_HORIZON] = "12M" then 3 else 0, Int64.Type)
in
    Ordered