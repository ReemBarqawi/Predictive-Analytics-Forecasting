// DataFile: opens a file under the DataFolder parameter through ONE folder connection (Folder.Contents), so Report
// Server sees one data source (one saved sign-in) instead of one per CSV file. Same bytes as File.Contents.
// file = the path below DataFolder, e.g. "02_facts\fact_claim.csv". A missing file or folder raises an error, as
// File.Contents did, so the queries' "Exists = not (try ...)[HasError]" checks keep working.
(file as text) as binary =>
let
    Parts = List.Select(Text.Split(file, "\"), each _ <> ""),
    Step = (folder as table, name as text) as any =>
        let
            Hits = Table.SelectRows(folder, each [Name] = name or [Name] = name & "\")
        in
            if Table.RowCount(Hits) = 0 then error Error.Record("DataFile", "Not found under DataFolder", file)
            else Hits{0}[Content],
    Result = List.Accumulate(Parts, Folder.Contents(DataFolder), (state, name) => Step(state, name))
in
    Result
