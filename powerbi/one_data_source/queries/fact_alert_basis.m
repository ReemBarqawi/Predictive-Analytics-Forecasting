let
    // Columns by name: a moved or added column never shifts the others; a missing one stops the refresh by name
    // Motor (step 11) and the other lines (step 25, plan F6; empty when absent). BOOK = Motor or the department
    Types = {{"ZONE", type text}, {"CLASS_DESC", type text}, {"POLICY_TYPE_DESC", type text}, {"WINDOW_START", type date}, {"WINDOW_END", type date}, {"DATA_CUTOFF", type date}, {"WINDOW_LABEL", type text}, {"EP_L12", type number}, {"CLAIMS_L12", type number}, {"CLAIM_COUNT_L12", Int64.Type}, {"EP_P12", type number}, {"CLAIMS_P12", type number}, {"CLAIM_COUNT_P12", Int64.Type}, {"COMMISSION_L12", type number}, {"ADMIN_L12", type number}, {"MODEL_CLAIMS_L12", type number}, {"CLASS_MODEL_FACTOR", type number}, {"CLASS_LR_L12", type number}, {"CRED_Z", type number}, {"CRED_K", type number}, {"TREND_SE_PTS", type number}, {"AVG_SEVERITY_L12", type number}, {"CLASS_AVG_SEVERITY_L12", type number}},
    Names = List.Transform(Types, each _{0}),
    Read = (file as text, cols as list) => Table.SelectColumns(Table.PromoteHeaders(Csv.Document(DataFile(file), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]), [PromoteAllScalars=true]), cols, MissingField.Error),
    Exists = (file as text) => not (try Binary.Length(DataFile(file)))[HasError],
    Motor = Table.AddColumn(Read("02_facts\fact_alert_basis.csv", Names), "BOOK", each "Motor"),
    LinesFile = "02_facts\fact_line_alert_basis.csv",
    Lines = if Exists(LinesFile) then Read(LinesFile, Names & {"BOOK"}) else #table(Names & {"BOOK"}, {}),
    #"Typed" = Table.TransformColumnTypes(Table.Combine({Motor, Lines}), Types & {{"BOOK", type text}}, "en-US")
in
    #"Typed"