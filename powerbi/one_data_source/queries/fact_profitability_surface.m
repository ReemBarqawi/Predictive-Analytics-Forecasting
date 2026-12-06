let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"premium_change", type number}, {"claim_cost_change", type number}, {"loss_ratio", type number}, {"combined_ratio", type number}, {"uw_profit", type number}, {"margin", type number}, {"status", type text}},
    Source = Csv.Document(DataFile("02_facts\fact_profitability_surface.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"