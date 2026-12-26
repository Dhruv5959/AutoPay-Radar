let
    Input = Csv.Document(File.Contents(ExportFolder & "\DimDate.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Input, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"date", type date},
        {"month_start", type date},
        {"year_month", type text},
        {"year", Int64.Type},
        {"month_number", Int64.Type}
    }, "en-US")
in
    Typed