let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"CHECK_GROUP", type text}, {"CHECK", type text}, {"MEASURE", type text}, {"HORIZON", type text}, {"MODEL", type text}, {"VALUE", type number}, {"BENCHMARK", type number}, {"THRESHOLD", type text}, {"STATUS", type text}, {"DATA_TO", type date}},
    Source = Csv.Document(DataFile("02_facts\fact_forecast_validation.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"