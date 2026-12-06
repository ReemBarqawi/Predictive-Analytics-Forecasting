let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Names = {"ALERT_ID", "SEVERITY", "SEVERITY_RANK", "TITLE", "ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "SEGMENT_LABEL", "CATEGORY", "METRIC_NAME", "METRIC_VALUE", "REQUIRES_ACTION", "ISSUE", "IMPACT", "ACTION", "DETECTED_DATE", "ALERT_RULE_ID"},
    Source = Csv.Document(DataFile("02_facts\fact_alerts.csv"),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    #"Promoted Headers" = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    #"By Name" = Table.SelectColumns(#"Promoted Headers", Names, MissingField.Error)
in
    #"By Name"