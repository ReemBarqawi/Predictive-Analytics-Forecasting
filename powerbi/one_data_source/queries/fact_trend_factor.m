let
    // Columns by name; empty when the step did not write the file
    Types = {{"TREND_FACTOR", type number}, {"TREND_FACTOR_RAW", type number}, {"BIAS_PTS", type number}, {"N_ORIGINS", type number}, {"ERROR_CORRECTED_PTS", type number}, {"ERROR_NO_CHANGE_PTS", type number}, {"FREQUENCY_CHANGE", type number}, {"SEVERITY_CHANGE", type number}},
    Names = List.Transform(Types, each _{0}),
    File = "02_facts\fact_trend_factor.csv",
    Exists = not (try Binary.Length(DataFile(File)))[HasError],
    Read = if Exists then Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(File), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), Names, MissingField.Error) else #table(Names, {}),
    Typed = Table.TransformColumnTypes(Read, Types, "en-US")
in
    Typed