let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    // Every line's levers (step 06, plan F6); BOOK = Motor or the other line's department
    Types = {{"ZONE", type text}, {"CLASS_DESC", type text}, {"POLICY_TYPE_DESC", type text}, {"gap_cr_pts", type number}, {"gap_sar", type number}, {"lever_repricing_cr_pts", type number}, {"lever_repricing_sar", type number}, {"lever_bonusmalus_cr_pts", type number}, {"lever_bonusmalus_sar", type number}, {"lever_uw_controls_cr_pts", type number}, {"lever_uw_controls_sar", type number}, {"lever_claims_mgmt_cr_pts", type number}, {"lever_claims_mgmt_sar", type number}, {"lever_distribution_cr_pts", type number}, {"lever_distribution_sar", type number}, {"after_actions_cr", type number}, {"after_actions_sar", type number}, {"baseline_cr", type number}, {"baseline_earned_premium", type number}, {"baseline_ultimate_claims", type number}, {"baseline_claim_count", Int64.Type}, {"baseline_exposure_years", type number}, {"baseline_avg_severity", type number}, {"baseline_frequency", type number}, {"pricing_adequacy", type number}, {"safe_zone_status", type text}, {"credibility_flag", type text}, {"BOOK", type text}, {"LEVER_SETTINGS", type text}},
    Source = Csv.Document(DataFile("02_facts\fact_lever_allocation.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"