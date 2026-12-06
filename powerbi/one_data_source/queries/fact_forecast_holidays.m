let
    Types = {{"METHOD", type text}, {"ERROR", type number}, {"CHOSEN", type logical}, {"PASSES_RULE", type logical}},
    Names = List.Transform(Types, each _{0}),
    File = "02_facts\fact_forecast_holidays.csv",
    Exists = not (try Binary.Length(DataFile(File)))[HasError],
    Read = if Exists then Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(File), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), Names, MissingField.Error) else #table(Names, {}),
    Blank = Table.ReplaceValue(Read, "", null, Replacer.ReplaceValue, {"PASSES_RULE"}),
    Typed = Table.TransformColumnTypes(Blank, Types, "en-US")
in
    Typed