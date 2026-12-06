let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"POLICY_YEAR", Int64.Type}, {"MONTH", type date}, {"MONTH_DATE", type date}, {"DAYS_IN_MONTH_EXPOSED", Int64.Type}, {"EARNED_PREMIUM", type number}, {"ZONE", type text}, {"CITY", type text}, {"CLASS_DESC", type text}, {"POLICY_TYPE_DESC", type text}, {"POLICIES_IN_FORCE", Int64.Type}},
    Source = Csv.Document(DataFile("02_facts\fact_earned_premium.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US"),
    // Report window read here, not from the dim_report_window query: Report Server's privacy check (formula firewall) stops a query that opens a file and also uses another query
    Window = Table.TransformColumnTypes(Table.PromoteHeaders(Csv.Document(DataFile("03_dims\dim_report_window.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), {{"FIRST_YEAR", Int64.Type}, {"CURRENT_YEAR", Int64.Type}}, "en-US"){0},
    #"Report Years" = Table.SelectRows(#"Changed Type", each [POLICY_YEAR] >= Window[FIRST_YEAR] and [POLICY_YEAR] <= Window[CURRENT_YEAR])
in
    #"Report Years"