let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"segment_level", type text}, {"segment_id", type text}, {"predicted", type number}, {"actual", type number}, {"cutoff_date", type date}, {"horizon_label", type text}, {"horizon_end", type date}, {"model", type text}, {"target", type text}, {"abs_error", type number}, {"signed_error", type number}, {"squared_error", type number}},
    Source = Csv.Document(DataFile("02_facts\fact_model_performance.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"