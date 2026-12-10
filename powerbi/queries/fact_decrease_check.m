let
    // P1-9 decrease check, one row per credible segment (step 09). "inf" = no price reaction is enough: loaded as blank
    Types = {{"BOOK", type text}, {"ZONE", type text}, {"CLASS_DESC", type text}, {"POLICY_TYPE_DESC", type text}, {"segment_id", type text}, {"policies", type number}, {"nochange_combined_ratio", type number}, {"nochange_profit", type number}, {"deepest_decrease", type number}, {"eligible_grow", type logical}, {"over_target", type logical}, {"k_needed_grow", type number}, {"k_needed_target", type number}, {"customers_needed", type number}, {"customers_given", type number}, {"claims_cut_needed", type number}, {"claims_cut_given", type number}},
    Source = Csv.Document(DataFile("02_facts\fact_decrease_check.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"No inf" = Table.ReplaceValue(#"By Name", each _, null, (v, o, n) => if v = "inf" or v = "" then n else v, {"k_needed_grow", "k_needed_target", "customers_needed", "customers_given", "claims_cut_needed", "claims_cut_given"}),
    #"Changed Type" = Table.TransformColumnTypes(#"No inf", Types, "en-US")
in
    #"Changed Type"
