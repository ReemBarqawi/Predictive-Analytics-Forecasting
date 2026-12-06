let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"METRIC", type text}, {"DISPLAY_NAME", type text}, {"FORMAT_TYPE", type text}, {"DIRECTION", Int64.Type}, {"DELTA_TYPE", type text}},
    Source = Csv.Document(DataFile("02_facts\dim_metric.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"