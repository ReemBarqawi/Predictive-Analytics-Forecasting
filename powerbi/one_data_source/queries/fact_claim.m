let
    // Report copy written by pipeline step 12: report years only
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    // Motor's claims and the other lines' (plan F6: each class at its own year; their policy keys are numbers above
    // 9e18-scale motor's never reach; columns their extract lacks stay empty). HIGH_SEVERITY_LIMIT = the line's high-cost claim
    Types = {{"BRANCH_NO", Int64.Type}, {"BRANCH_NAME", type text}, {"OFFICE_NO", Int64.Type}, {"OFFICE_NAME", type text}, {"DEPARTMENT_NO", Int64.Type}, {"DEPARTMENT_NAME", type text}, {"COB", Int64.Type}, {"COB_DESC", type text}, {"POLICY_TYPE", Int64.Type}, {"POLICY_TYPE_DESC", type text}, {"SOURCE_NO", Int64.Type}, {"SOURCE_DESC", type text}, {"POLICY_NO", Int64.Type}, {"POLICY_YEAR", Int64.Type}, {"CLM_NO", type text}, {"CLM_YEAR", Int64.Type}, {"ACC_TYPE", Int64.Type}, {"ACC_TYPE_DESC", type text}, {"CLIENT_NO", Int64.Type}, {"CLIENT_NAME", type text}, {"ACC_DATE", type date}, {"CLOSE_DATE", type datetime}, {"EST_OWN", type number}, {"EST_TP", type number}, {"PAID_OWN", type number}, {"PAID_TP", type number}, {"TOTAL_EST", type number}, {"TOTAL_PAID", type number}, {"CLAIM_PERIOD", Int64.Type}, {"RECOVERY_AMT", type number}, {"ACCOUNTING_YEAR", Int64.Type}, {"ORIGINAL_POLICY_NO", Int64.Type}, {"POLICY_MATCHED", type logical}, {"REPORT_DATE", type datetime}, {"IS_CLOSED", type logical}, {"ULTIMATE_CLAIM", type number}, {"CASE_RESERVE", type number}, {"INCURRED", type number}, {"IBNR_COMPONENT", type number}, {"DEV_MONTHS", Int64.Type}, {"HIGH_SEVERITY_LIMIT", type number}},
    Names = List.Transform(Types, each _{0}),
    Read = (file as text, missing) => Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(file), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), Names, missing),
    Exists = (file as text) => not (try Binary.Length(DataFile(file)))[HasError],
    Motor = Read("02_facts\fact_claim_report.csv", MissingField.Error),
    LinesFile = "02_facts\fact_line_claim_report.csv",
    Lines = if Exists(LinesFile) then Read(LinesFile, MissingField.UseNull) else #table(Names, {}),
    #"Changed Type" = Table.TransformColumnTypes(Table.Combine({Motor, Lines}), Types, "en-US")
in
    #"Changed Type"