let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"DEPARTMENT", type text}, {"CLASS_DESC", type text}, {"POLICY_YEAR", Int64.Type}, {"YEAR_STATUS", type text}, {"POLICIES", Int64.Type}, {"POLICIES_USED", type number}, {"PREMIUM", type number}, {"PREMIUM_USED", type number}, {"COMMISSION_USED", type number}, {"POLICIES_LEFT_OUT", type text}, {"CLAIMS", type number}, {"CLAIMS_USED", type number}, {"INCURRED", type number}, {"INCURRED_USED", type number}, {"PAID", type number}, {"MATCHED_KEY", type number}, {"MATCHED_NUMBER_YEAR_CLASS", type number}, {"MATCHED_UNMATCHED", type number}, {"PRIOR_MEDIAN_POLICIES", type number}, {"INCOMPLETE_SIGN", type text}, {"CHECK_VERY_LARGE", type number}, {"CLASS_NO", Int64.Type}},
    Source = Csv.Document(DataFile("02_facts\fact_line_quality.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", List.Transform(Types, each _{0}), MissingField.Error),
    #"Changed Type" = Table.TransformColumnTypes(#"By Name", Types, "en-US")
in
    #"Changed Type"