let
    Input = Csv.Document(File.Contents(ExportFolder & "\DimBank.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Input, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"bank_id", type text},
        {"bank_name", type text}
    }, "en-US")
in
    Typed