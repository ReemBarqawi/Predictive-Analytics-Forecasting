let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    Types = {{"ZONE", type text}, {"CLASS_DESC", type text}, {"POLICY_TYPE_DESC", type text}, {"POLICY_YEAR", Int64.Type}, {"EARNED_PREMIUM", type number}, {"ULTIMATE_CLAIMS", type number}, {"CLAIM_COUNT", Int64.Type}, {"EXPOSURE_YEARS", type number}, {"POLICY_COUNT", Int64.Type}, {"COMMISSION_SUM", type number}, {"LOSS_RATIO", type number}, {"COMMISSION_RATIO", type number}, {"ADMIN_EXPENSE", type number}, {"EXPENSE_RATIO", type number}, {"COMBINED_RATIO", type number}, {"UW_PROFIT", type number}, {"PURE_PREMIUM_PER_YEAR", type number}, {"AVG_PREMIUM_PER_POLICY", type number}, {"BREAK_EVEN_TOTAL", type number}, {"BREAK_EVEN_PER_EXPOSURE", type number}, {"MAX_SAFE_DISCOUNT", type number}, {"SAFE_ZONE_STATUS", type text}, {"CREDIBILITY_FLAG", type text}, {"CLAIMS_BASIS", type text}, {"ACTUAL_ULTIMATE_CLAIMS", type number}, {"ACTUAL_CLAIM_COUNT", Int64.Type}, {"MODEL_EXPECTED_CLAIMS", type number}, {"MODEL_EXPECTED_CLAIM_COUNT", type number}},
    Names = List.Transform(Types, each _{0}),
    Read = (file as text) => Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(file), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), Names, MissingField.Error),
    Exists = (file as text) => not (try Binary.Length(DataFile(file)))[HasError],
    Motor = Read("02_facts\fact_segment_performance_by_year.csv"),
    // Other lines (step 21), same columns; empty for a motor-only company (no file), a missing column still stops the refresh
    LinesFile = "02_facts\fact_line_segment_performance_by_year.csv",
    Lines = if Exists(LinesFile) then Read(LinesFile) else #table(Names, {}),
    #"Changed Type" = Table.TransformColumnTypes(Table.Combine({Motor, Lines}), Types, "en-US"),
    // Report window read here, not from the dim_report_window query: Report Server's privacy check (formula firewall) stops a query that opens a file and also uses another query
    Window = Table.TransformColumnTypes(Table.PromoteHeaders(Csv.Document(DataFile("03_dims\dim_report_window.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), {{"FIRST_YEAR", Int64.Type}, {"CURRENT_YEAR", Int64.Type}}, "en-US"){0},
    #"Report Years" = Table.SelectRows(#"Changed Type", each [POLICY_YEAR] >= Window[FIRST_YEAR] and [POLICY_YEAR] <= Window[CURRENT_YEAR]),
    LargeKeys = {"ZONE", "CLASS_DESC", "POLICY_TYPE_DESC", "POLICY_YEAR"},
    // LARGE_SPREAD: what comes back of the line's large claims (steps 14 and 21); LARGE_SPREAD_PAID is its paid part
    LargeTypes = {{"ZONE", type text}, {"CLASS_DESC", type text}, {"POLICY_TYPE_DESC", type text}, {"POLICY_YEAR", Int64.Type}, {"LARGE_CLAIMS", type number}, {"LARGE_REPORTED", type number}, {"LARGE_PAID", type number}, {"LARGE_SPREAD", type number}, {"LARGE_SPREAD_PAID", type number}},
    LargeNames = List.Transform(LargeTypes, each _{0}),
    LargeValues = List.RemoveItems(LargeNames, LargeKeys),
    LargeRead = (file as text) => if Exists(file) then Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(file), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), LargeNames, MissingField.Error) else #table(LargeNames, {}),
    Large = Table.TransformColumnTypes(Table.Combine({LargeRead("02_facts\fact_claims_large.csv"), LargeRead("02_facts\fact_line_claims_large.csv")}), LargeTypes, "en-US"),
    Joined = Table.ExpandTableColumn(Table.NestedJoin(#"Report Years", LargeKeys, Large, LargeKeys, "L", JoinKind.LeftOuter), "L", LargeValues),
    Filled = Table.ReplaceValue(Joined, null, 0, Replacer.ReplaceValue, LargeValues)
in
    Filled