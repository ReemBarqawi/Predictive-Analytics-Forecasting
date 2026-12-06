let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"DEPARTMENT", type text}, {"CLASS_DESC", type text}, {"STATUS", type text}, {"YEARS_USED", type text}, {"N_YEARS", Int64.Type}, {"PREMIUM_ALL", type number}, {"PREMIUM", type number}, {"CLAIMS", type number}, {"INCURRED", type number}, {"INCURRED_CAPPED", type number}, {"LARGE_LOSS_CAP", type number}, {"EXCESS_LOAD", type number}, {"LOSS_RATIO", type number}, {"CREDIBILITY_Z", type number}, {"COMPLEMENT_LR", type number}, {"COMPLEMENT_SOURCE", type text}, {"CREDIBLE_LR", type number}, {"COMMISSION_RATIO", type number}, {"ADMIN_RATIO", type number}, {"COMBINED_RATIO", type number}, {"TARGET_COMBINED_RATIO", type number}, {"INDICATED_CHANGE", type number}, {"DEVELOPMENT", type text}, {"BASIS", type text}, {"CLASS_NO", Int64.Type}},
    Source = Csv.Document(DataFile("02_facts\fact_line_pricing.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"