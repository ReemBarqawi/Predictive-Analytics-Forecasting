let
    // Columns by name; empty when the step did not write the file
    Types = {{"METHOD", type text}, {"ERROR", type number}, {"STD_ERROR", type number}, {"N_ORIGINS", type number}, {"CHOSEN", type logical}},
    Names = List.Transform(Types, each _{0}),
    File = "02_facts\fact_forecast_premium_method.csv",
    Exists = not (try Binary.Length(DataFile(File)))[HasError],
    Read = if Exists then Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(File), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), Names, MissingField.Error) else #table(Names, {}),
    Typed = Table.TransformColumnTypes(Read, Types, "en-US")
in
    Typed