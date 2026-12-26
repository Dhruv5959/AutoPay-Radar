let
    Input = Csv.Document(File.Contents(ExportFolder & "\QualityCounts.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Input, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"filename_month", type text},
        {"validation_status", type text},
        {"records", Int64.Type}
    }, "en-US")
in
    Typed