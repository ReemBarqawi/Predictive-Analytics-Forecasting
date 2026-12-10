let
    // P1-9 decrease check, one verdict per book (step 09): worth it now / worth testing / not worth it
    Types = {{"BOOK", type text}, {"verdict", type text}, {"reason", type text}, {"segments_checked", Int64.Type}, {"segments_well_under_target", Int64.Type}, {"segments_grow_now", Int64.Type}, {"min_k_needed_grow", type number}, {"strongest_case_k", type number}, {"max_believable_k", type number}, {"segments_over_target", Int64.Type}, {"segments_target_by_decrease", Int64.Type}, {"min_k_needed_target", type number}, {"closest_claims_cut_needed", type number}, {"closest_claims_cut_given", type number}, {"new_customer_mix", type text}},
    Source = Csv.Document(DataFile("02_facts\fact_decrease_verdict.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"No inf" = Table.ReplaceValue(#"By Name", each _, null, (v, o, n) => if v = "inf" or v = "" then n else v, {"min_k_needed_grow", "min_k_needed_target", "closest_claims_cut_needed", "closest_claims_cut_given"}),
    #"Changed Type" = Table.TransformColumnTypes(#"No inf", Types, "en-US")
in
    #"Changed Type"
