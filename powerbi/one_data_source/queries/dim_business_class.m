let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"CLASS_NO", Int64.Type}, {"CLASS_DESC", type text}, {"DEPARTMENT", type text}},
    Source = Csv.Document(DataFile("03_dims\dim_business_class.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"