let
    // One row per plan (step 27). Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"SCENARIO_KEY", type text}, {"SCENARIO_LABEL", type text}, {"SCENARIO_NAME", type text}, {"KIND", type text}, {"STATUS", type text}, {"PRICE_CHANGE", type number}, {"COMMISSION_CHANGE", type number}, {"ADMIN_CHANGE", type number}, {"NB_GROWTH", type number}, {"FREQUENCY_TREND", type number}, {"CLAIMS_INFLATION", type number}, {"PRICE_CASE", type text}, {"SCOPE", type text}, {"NOTE", type text}, {"SAVED_BY", type text}, {"SAVED_AT", type text}, {"SORT", Int64.Type}, {"SAVE_URL", type text}, {"PLAN_ID", Int64.Type}, {"SAVES", Int64.Type}, {"SEGMENTS", Int64.Type}},
    Source = Csv.Document(DataFile("03_dims\dim_scenario.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"
