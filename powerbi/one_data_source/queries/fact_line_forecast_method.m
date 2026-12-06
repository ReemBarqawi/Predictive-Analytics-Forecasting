let
    // Columns by name; empty when the step did not write the file
    Types = {{"DEPARTMENT", type text}, {"CLASS_DESC", type text}, {"PREMIUM_METHOD", type text}, {"PREMIUM_ERROR_12M", type number}, {"CLAIMS_METHOD", type text}, {"CLAIMS_ERROR_12M", type number}, {"CLAIMS_ORIGINS", type number}, {"STATUS", type text}},
    Names = List.Transform(Types, each _{0}),
    File = "02_facts\fact_line_forecast_method.csv",
    Exists = not (try Binary.Length(DataFile(File)))[HasError],
    Read = if Exists then Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(File), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), Names, MissingField.Error) else #table(Names, {}),
    Typed = Table.TransformColumnTypes(Read, Types, "en-US")
in
    Typed