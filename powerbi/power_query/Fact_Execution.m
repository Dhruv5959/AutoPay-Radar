let
    Input = Csv.Document(File.Contents(ExportFolder & "\FactExecution.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Input, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"record_id", type text},
        {"bank_id", type text},
        {"reporting_month", type date},
        {"approval_rate", type number},
        {"bd_rate", type number},
        {"td_rate", type number},
        {"in_balanced_cohort", Int64.Type}
    }, "en-US"),
    UniqueRows = if Table.RowCount(Table.Distinct(Typed, {"bank_id","reporting_month"})) <> Table.RowCount(Typed)
        or List.Count(List.Distinct(Typed[record_id])) <> Table.RowCount(Typed)
        then error "Duplicate execution key" else Typed,
    Early = Table.SelectRows(UniqueRows, each [reporting_month] >= #date(2025,1,1) and [reporting_month] <= #date(2025,5,1)),
    Presence = Table.Group(Early, {"bank_id"}, {{"n", each List.Count(List.Distinct([reporting_month])), Int64.Type}}),
    Members = List.Buffer(Table.SelectRows(Presence, each [n]=5)[bank_id]),
    Historical = Table.AddColumn(UniqueRows, "is_original", each List.Contains(Members,[bank_id]) and [reporting_month] <= #date(2025,5,1) and [reporting_month] >= #date(2025,1,1), type logical),
    // Check every key against the separate release membership ledger before exposing rate flags.
    Ledger = Table.PromoteHeaders(Csv.Document(File.Contents(ExportFolder & "\..\cohort_membership.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv])),
    Verified = Table.NestedJoin(Historical, {"record_id","bank_id"}, Ledger, {"record_id","bank_id"}, "audit", JoinKind.LeftOuter),
    RateGate = Table.AddColumn(Verified, "is_rate_eligible", each if Table.RowCount([audit])=1 then true else error "Eligibility ledger mismatch", type logical),
    Evidence = Table.AddColumn(RateGate, "source_verified", each if [is_rate_eligible] and [reporting_month] <> null then true else error "Unverified month", type logical),
    Result = Table.RemoveColumns(Evidence, {"audit"})
in
    Result