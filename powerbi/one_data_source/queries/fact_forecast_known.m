let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"MONTH_DATE", type date}, {"CLAIMS_BASIS", type text}, {"RECORDED_CLAIMS", type number}, {"TERM_RUN_SHARE", type number}},
    Source = Csv.Document(DataFile("02_facts\fact_forecast_known.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"