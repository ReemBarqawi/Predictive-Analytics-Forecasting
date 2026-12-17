let
    // P2 Path to Profitability: the company's actions, one row per action and segment (pipeline/28_path_to_profit.py).
    // Empty (columns only) until the company enters an action. Columns by name, as the other queries.
    Types = {{"ACTION_ID", Int64.Type}, {"PRIORITY", Int64.Type}, {"NAME", type text}, {"OWNER", type text}, {"SCOPE", type text}, {"ITEM", type text}, {"ITEM_LABEL", type text}, {"CHANGE", type number}, {"START_MONTH", Int64.Type}, {"PHASE", type text}, {"PHASE_SORT", Int64.Type}, {"BASIS", type text}, {"BASIS_LABEL", type text}, {"SIZED", type logical}, {"CHECK", type text}, {"NOTE", type text}, {"ENTERED_BY", type text}, {"ENTERED_AT", type text}, {"segment_id", type text}},
    Source = Csv.Document(DataFile("02_facts\fact_ptp_actions.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"
