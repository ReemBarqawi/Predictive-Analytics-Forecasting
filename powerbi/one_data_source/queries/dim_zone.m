let
    // One row per office. LATITUDE / LONGITUDE / LOCATION_BASIS from pipeline/zone_mapping.py
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"OFFICE_NAME", type text}, {"CITY", type text}, {"REGION", type text}, {"ZONE", type text}, {"LATITUDE", type number}, {"LONGITUDE", type number}, {"LOCATION_BASIS", type text}},
    Source = Csv.Document(DataFile("03_dims\dim_zone.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"