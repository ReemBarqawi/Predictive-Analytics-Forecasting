let
    // P1 Portfolio Plan: one row per segment with its decision (Keep / Optimal / What-If), source and check
    // (pipeline/portfolio_plan.py, written by step 27). Columns by name, as the other queries.
    Types = {{"segment_id", type text}, {"ZONE", type text}, {"CLASS_DESC", type text}, {"POLICY_TYPE_DESC", type text}, {"DECISION", type text}, {"SOURCE_KEY", type text}, {"SOURCE_LABEL", type text}, {"SOURCE_STATUS", type text}, {"PRICE_CHANGE", type number}, {"COMMISSION_CHANGE", type number}, {"ADMIN_CHANGE", type number}, {"NB_GROWTH", type number}, {"OPTIMAL_PRICE_CHANGE", type number}, {"NOCHANGE_COMBINED_RATIO", type number}, {"OPTIMAL_COMBINED_RATIO", type number}, {"CHECK", type text}, {"CHECK_LEVEL", type text}, {"CHECK_SORT", Int64.Type}, {"PLAN_STATUS", type text}, {"APPROVED_BY", type text}, {"APPROVED_AT", type text}, {"APPROVED_DATA_CUTOFF", type text}, {"WHATIF_KEY", type text}, {"WHATIF_LABEL", type text}},
    Source = Csv.Document(DataFile("02_facts\fact_portfolio_plan.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"
