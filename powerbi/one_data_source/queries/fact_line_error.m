let
    Types = {{"CLASS_DESC", type text}, {"SERIES", type text}, {"HORIZON", type text}, {"ERROR", type number}, {"BENCHMARK", type number}, {"N_ORIGINS", type number}, {"CLAIMS", type number}, {"TESTED", type logical}},
    Names = List.Transform(Types, each _{0}),
    File = "02_facts\fact_line_error.csv",
    Exists = not (try Binary.Length(DataFile(File)))[HasError],
    Read = if Exists then Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(File), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), Names, MissingField.Error) else #table(Names, {}),
    Typed = Table.TransformColumnTypes(Read, Types, "en-US")
in
    Typed