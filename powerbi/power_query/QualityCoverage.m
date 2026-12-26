let
    Input = Csv.Document(File.Contents(ExportFolder & "\QualityCoverage.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Input, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"filename_month", type text},
        {"active_rows", Int64.Type},
        {"confirmed_rows", Int64.Type},
        {"rate_eligible_rows", Int64.Type},
        {"balanced_rows", Int64.Type},
        {"provisional_rows", Int64.Type},
        {"quarantined_rows", Int64.Type},
        {"unresolved_rows", Int64.Type},
        {"volume_eligible_rows", Int64.Type},
        {"active_sources", Int64.Type},
        {"replacement_rows", Int64.Type},
        {"heading_matches", Int64.Type},
        {"usable_share", type number}
    }, "en-US"),
    State = Table.AddColumn(Typed, "source_state", each if [confirmed_rows]=[active_rows] then "Confirmed" else if [confirmed_rows]=0 then "Unresolved" else "Partial", type text)
in
    State