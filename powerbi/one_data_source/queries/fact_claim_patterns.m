let
    // Columns by name; empty when step 26 did not write the file (no vehicle data)
    Types = {{"LINE", type text}, {"PATTERN_GROUP", type text}, {"PATTERN", type text}, {"SORT", type number}, {"MEASURE", type text}, {"EFFECT", type number}, {"LOWEST", type number}, {"HIGHEST", type number}, {"YEARS", type number}, {"FIRST_YEAR", type number}, {"LAST_YEAR", type number}, {"HOLDS", type logical}, {"TEXT", type text}},
    Names = List.Transform(Types, each _{0}),
    File = "02_facts\fact_claim_patterns.csv",
    Exists = not (try Binary.Length(DataFile(File)))[HasError],
    Read = if Exists then Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(File), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), Names, MissingField.Error) else #table(Names, {}),
    Typed = Table.TransformColumnTypes(Read, Types, "en-US"),
    Suffix = (m) => if m = "Cost per claim" then " (cost per claim)" else if Text.StartsWith(m, "Premium written") then " (premium)" else if m = "Claims" then " (claims)" else "",
    Step = (m) => if m = "Cost per claim" then 1000 else if m = "Premium written" then 2000 else if Text.StartsWith(m, "Premium written") then 2000 else if m = "Claims" then 3000 else 0,
    Labelled = Table.AddColumn(Typed, "ORDER", each Step([MEASURE]) + (if [PATTERN_GROUP] = "Holiday" then 100 else if [PATTERN_GROUP] = "Month" then 200 else 300) + [SORT], type number),
    Ordered = Table.FromRecords(Table.TransformRows(Labelled, (r) => Record.TransformFields(r, {"PATTERN", each _ & Suffix(r[MEASURE])})), Value.Type(Labelled))
in
    Ordered