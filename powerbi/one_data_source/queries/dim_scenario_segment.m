let
    // Each plan's own values per segment (step 27): every slider, newest save per slider. Segments not listed stay at no change.
    Types = {{"SCENARIO_KEY", type text}, {"segment_id", type text}, {"PRICE_CHANGE", type number}, {"COMMISSION_CHANGE", type number}, {"ADMIN_CHANGE", type number}, {"NB_GROWTH", type number}, {"FREQUENCY_TREND", type number}, {"CLAIMS_INFLATION", type number}, {"PRICE_CASE", type text}},
    Source = Csv.Document(DataFile("03_dims\dim_scenario_segment.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"
