let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"ORIGIN", type text}, {"HORIZON", type text}, {"PREMIUM", type number}, {"CLAIMS", type number}, {"CLAIMS_EX", type number}, {"LOSS_RATIO_EX", type number}, {"COUNT", type number}, {"LOSS_RATIO", type number}, {"SEVERITY", type number}},
    Source = Csv.Document(DataFile("02_facts\fact_forecast_total_miss.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"