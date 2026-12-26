let
    Input = Csv.Document(File.Contents(ExportFolder & "\QualityIssues.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Input, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"validation_status", type text},
        {"issue_code", type text},
        {"affected_rows", Int64.Type}
    }, "en-US")
in
    Typed