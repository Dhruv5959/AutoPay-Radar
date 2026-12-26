let
    Input = Csv.Document(File.Contents(ExportFolder & "\DimDataQuality.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Input, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"validation_status", type text}
    }, "en-US")
in
    Typed