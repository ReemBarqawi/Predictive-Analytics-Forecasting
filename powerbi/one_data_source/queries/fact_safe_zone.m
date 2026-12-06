let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"ZONE", type text}, {"CLASS_DESC", type text}, {"POLICY_TYPE_DESC", type text}, {"EARNED_PREMIUM", type number}, {"BREAK_EVEN_TOTAL", type number}, {"MAX_SAFE_DISCOUNT", type number}, {"SAFE_ZONE_STATUS", type text}, {"COMBINED_RATIO", type number}, {"CREDIBILITY_FLAG", type text}},
    Source = Csv.Document(DataFile("02_facts\fact_safe_zone.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"