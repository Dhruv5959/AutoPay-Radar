# Evidence behind the Phase 04 decisions

| Problem | Evidence | Alternatives | Choice and reason | Limitation |
|---|---|---|---|---|
| Preserve originals | Existing raw_data and a separate plan | Relocate, copy or scan in place | Scan two designated roots in place. Hash every source to detect replacement. | Identical files in both roots are flagged. SHA-256 cannot establish authorship. |
| Identify tables | Sheet names vary and formatted rows can extend far below data | Fixed addresses or named columns | Match cleaned headers and collect all populated rows. Retain type, format and position for audit. | Severe layout changes need inspection. A sheet without a recognizable table may require manual extraction. |
| Assign dates | File names can disagree with titles | Trust filename, trust title or defer | Preserve both and require agreement plus hash-bound evidence. Hold shared headings to avoid accidental double counting. | Some legitimate months may be held. |
| Interpret percentages | Marked text, formatted fractions and unmarked values coexist | Uniform scaling, residual inference or explicit evidence | Honor markers and numeric formats. Keep ambiguous rates null to avoid a hundredfold error. | Unmarked source values need clarification. |
| Set tolerance | Three fields often display two percentage decimals | Exact equality, forced totals or bounded difference | Allow 0.0002 decimal. Three independent nearest-rounding errors can total 0.015 percentage points. A 0.02 threshold covers this without changing values. | Small mistakes can pass. Investigate systematic drift. |
| Link names | Case, suffixes and historical labels vary | Fuzzy matching, exact text or conservative keys | Use case and spacing keys for provisional IDs. Require documented verification for identity. Suffix suggestions only support review. | A name may refer to different institutions over time. Such cases require a dated mapping extension before approval. |
| Investigate repeats | Different binary files can show the same table | Hash files alone, discard one copy or compare rows | Compare multiset signatures using all rates and volume, then a second volume-only rounding pass. Preserve both sides. | A two-decimal match is only a review signal. Invalid groups lack numeric signatures. |
| Avoid inflated precision | The volume header omits the scale | Assume counts, assume a multiplier or hold | Require explicit verified units. Same-file provisional weighting cancels a common scale. | Mixed scales invalidate that calculation. Rounded source quantities remain estimates. |
| Compare spreadsheet figures | Displayed benchmarks have two decimals | Exact match or a fixed rate tolerance | Compare unrounded results to expected figures within 0.01 percentage points and check extreme labels. | Agreement verifies arithmetic only. |
| Retain traceability | A business key can repeat or be unknown | Delete conflicts, use business keys or source IDs | Key every physical source row by path, hash, sheet and row. Export all statuses and separate eligible subsets. | Renaming a file changes its record IDs. |
| Select storage | Human inspection, typed data and local queries each matter | CSV only, remote infrastructure or local formats | CSV for review, Parquet for schema and DuckDB for local tables. Guard exports through readback and reconciliation. | CSV readers may infer types. Close local file handles before reruns. |

Unresolved decisions and the evidence needed are tracked separately in [DECISIONS.md](../DECISIONS.md).

## Phase 04J decisions

| Problem | Evidence | Alternatives | Decision and reason | Limitation |
|---|---|---|---|---|
| Conflicting source versions | One official download matches an original carrying a different filename month | Relabel, discard, or version | Keep both originals and add the reviewed download with a supersession link. This preserves custody and prevents double counting. | A selector alone cannot verify an entire file. |
| Errors in official files | Exact downloaded bytes reproduce invalid cells | Infer residuals, drop records or quarantine | Hold every affected row while retaining file verification separately. A verified file can contain errors. | Only an authoritative correction can supply missing facts. |
| Missing measurement units | Header gives no scale | Block every analysis or split eligibility | Permit verified rate-only comparisons, with normalized volume required for weighting. | No attempt estimates or volume-based claims. |
| Institution continuity | Dated RBI notices and government amalgamation orders | Current names for all years or effective periods | Limit each reviewed mapping to supported months. Hold unresolved codes and names spanning different entities. | Registry matching identifies labels, without certifying the original attribution of a statistic. |
| Distribution | Visible downloads and restrictive site terms | Public workbook, derived dashboard or code-only | Keep evidence and analysis private. Use synthetic demonstrations if separately requested. | Written clarification is still required for each public use. |
