let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"model_version", type text}, {"policy_year", Int64.Type}, {"premium_grid", type text}, {"baseline_renewal", type number}, {"sensitivity_cases", type text}, {"risk_gamma", type number}, {"admin_rate_of_baseline_premium", type number}, {"ext_freq_trend", Int64.Type}, {"ext_severity_inflation", Int64.Type}, {"target_margin", type number}, {"tech_tolerance", type number}, {"retention_floor", type number}, {"portfolio_retention_floor", type number}, {"premium_change_min", type number}, {"premium_change_max", type number}, {"min_profit_improvement", Int64.Type}, {"contraction_flag_threshold", type number}, {"min_segment_policies", Int64.Type}, {"target_combined_ratio", type number}, {"floor_sensitivity", type text}, {"run_ts", type datetime}},
    Source = Csv.Document(DataFile("02_facts\fact_optimizer_run.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"