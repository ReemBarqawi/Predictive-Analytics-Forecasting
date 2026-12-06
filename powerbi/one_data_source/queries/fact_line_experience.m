let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"DEPARTMENT", type text}, {"CLASS_DESC", type text}, {"POLICY_YEAR", Int64.Type}, {"YEAR_STATUS", type text}, {"PREMIUM_USED", type number}, {"COMMISSION_USED", type number}, {"CLAIMS", type number}, {"INCURRED", type number}, {"CAPPED", type number}, {"USED", type logical}, {"LOSS_RATIO", type number}, {"CLASS_NO", Int64.Type}},
    Source = Csv.Document(DataFile("02_facts\fact_line_experience.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"