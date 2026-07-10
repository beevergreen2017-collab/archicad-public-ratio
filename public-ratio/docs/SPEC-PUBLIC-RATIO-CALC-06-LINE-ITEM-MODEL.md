# SPEC-PUBLIC-RATIO-CALC-06: Line Item Model

## Status

Draft specification. No engine, formula, or existing fixture changes in this document.

## Purpose

The Line Item Model bridges the source Excel workbook and public-ratio domain buckets.

It exists because raw BIM fields such as `區分所有`, `Zone Name`, and `Category` do not directly reproduce the Excel golden bucket totals.

## Model

```text
Line Item
↓
Bucket
```

Then:

```text
Bucket
↓
Formula
```

The calculation formula must consume bucket totals only. It should not know about Excel row names or BIM Zone fields.

## Line Item Contract

Each line item has:

```json
{
  "line_item": "住宅",
  "bucket": "Private",
  "area": 6191.20
}
```

Required fields:

- `line_item`
- `bucket`
- `area`

Allowed buckets:

- `Private`
- `Limited Common`
- `General Common`
- `Parking`

## Registration-Grade Line Item Fixture

Fixture file:

```text
fixtures/<case_id>_line_items.json
```

This fixture stores line items that add back to the known registration-grade bucket totals:

```text
Private = 11681.48
Limited Common = 3781.40
General Common Gross = 7766.90
Parking Object Area = 0.00
```

The row-level split should be verified against the original Excel workbook before production use.

## Validation

Validation compares:

```text
Line Item Sum
```

against:

```text
Golden Bucket Total
```

Tolerance:

```text
±0.01 m² per bucket
```

Validation process:

1. Group line items by `bucket`.
2. Sum `area`.
3. Compare the sum to `expectedBucketTotals`.
4. Fail if any bucket differs by more than `±0.01 m²`.

## BIM Grouped Report Integration

Future flow:

```text
BIM ZoneRecord[]
↓
Grouped BIM Report by Zone Name + Category + 區分所有
↓
Excel Line Item Mapping
↓
Bucket Totals
↓
compute_public_ratio()
```

The grouped BIM report should map each BIM group to a `line_item`, not directly to the final formula bucket. This keeps Excel reconciliation auditable.

## Open Items

- Confirm every line item area against the source Excel workbook.
- Identify whether `機電設備空間` belongs to Limited Common or General Common for each project.
- Confirm whether parking rows include only BIM `停車空間` or also schedule-level adjustment rows.
- Add tests that validate the active-project line-item fixture against `expectedBucketTotals`.
