let
    // Report copy written by pipeline step 12: report years only, the columns the report uses
    // Motor's and the other lines' (plan F6: each class at its own year; empty when absent)
    Types = {{"POLICY_YEAR", Int64.Type}, {"ZONE", type text}, {"CLASS_DESC", type text}, {"POLICY_TYPE_DESC", type text}, {"IS_CANCELLED", type logical}},
    Names = List.Transform(Types, each _{0}),
    Read = (file as text) => Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(file), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), Names, MissingField.Error),
    Exists = (file as text) => not (try Binary.Length(DataFile(file)))[HasError],
    Motor = Read("02_facts\fact_policy_pricing_report.csv"),
    LinesFile = "02_facts\fact_line_policy_report.csv",
    Lines = if Exists(LinesFile) then Read(LinesFile) else #table(Names, {}),
    #"Changed Type" = Table.TransformColumnTypes(Table.Combine({Motor, Lines}), Types, "en-US")
in
    #"Changed Type"