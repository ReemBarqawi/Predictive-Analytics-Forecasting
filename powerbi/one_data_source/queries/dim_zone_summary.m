let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"REGION", type text}, {"ZONE", type text}},
    Source = Csv.Document(DataFile("03_dims\dim_zone.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US"),
    #"Removed Duplicates" = Table.Distinct(#"Changed Type", {"REGION"}),
    // The pipeline files a row whose office is unknown (e.g. a claim that matched no policy) under zone "Unspecified"
    // (steps 01, 21): always list it, so the slicer shows it by name instead of (Blank)
    WithUnspecified = if List.Contains(#"Removed Duplicates"[ZONE], "Unspecified") then #"Removed Duplicates"
        else Table.Combine({#"Removed Duplicates", #table(type table [REGION = text, ZONE = text], {{"Unspecified", "Unspecified"}})})
in
    WithUnspecified