let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"REGION", type text}, {"ZONE", type text}},
    Source = Csv.Document(DataFile("03_dims\dim_zone.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US"),
    // One row per zone (the relationship key). The pipeline lists the "Unspecified" zone in dim_zone only when a
    // report row uses it (plan 6a, step 12), so nothing is added here
    #"Removed Duplicates" = Table.Distinct(#"Changed Type", {"ZONE"})
in
    #"Removed Duplicates"