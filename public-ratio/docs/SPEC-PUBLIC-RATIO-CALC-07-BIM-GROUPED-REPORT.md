# SPEC-PUBLIC-RATIO-CALC-07: BIM Grouped Report Model

## Status

Draft specification. No engine, fixture, or formula changes in this document.

## A. Purpose

The BIM Grouped Report Model converts raw Zone records into auditable grouped rows.

```text
552 Zone records
↓
Grouped Rows
```

The purpose is to reconcile BIM extraction with Excel line items before area buckets are sent to the formula layer.

## B. Grouping Key

Group Zone records by:

```text
Zone Name
Category
區分所有
```

This grouping key is the first reconciliation surface between BIM and Excel.

## C. Grouped Row Contract

Each grouped row has:

```json
{
  "zone_name": "...",
  "category": "...",
  "coownership": "...",
  "count": 0,
  "total_area": 0.0
}
```

Required fields:

- `zone_name`
- `category`
- `coownership`
- `count`
- `total_area`

Optional future fields:

- `story_summary`
- `sample_guids`
- `sample_element_ids`
- `review_required`
- `mapping_status`

## D. Example

Example grouped row:

```text
Zone Name = 住宅
Category = H-2
區分所有 = 專有部分
count = 321
area = 6191.20
```

As JSON:

```json
{
  "zone_name": "住宅",
  "category": "H-2",
  "coownership": "專有部分",
  "count": 321,
  "total_area": 6191.20
}
```

## E. Line Item Mapping

The grouped row does not go directly to the final formula bucket.

It maps through Excel line-item concepts:

```text
Grouped Row
↓
Line Item

Line Item
↓
Bucket
```

Example:

```text
Grouped Row:
  Zone Name = 住宅
  Category = H-2
  區分所有 = 專有部分

Line Item:
  住宅

Bucket:
  Private
```

This keeps the reconciliation auditable and aligned with the Excel workbook.

## F. Validation

Validation is layered:

```text
Grouped Rows Sum
↓ compare
Zone Total Area

Line Item Sum
↓ compare
Golden Line Item Total

Bucket Sum
↓ compare
Golden Bucket Total
```

### Grouped Rows Sum

The sum of `total_area` across grouped rows must equal the sum of raw Zone `area`.

### Line Item Sum

Grouped rows mapped to each line item must match the expected line-item total from:

```text
fixtures/<case_id>_line_items.json
```

### Bucket Sum

Line items aggregated to buckets must match:

```text
Private = 11681.48
Limited Common = 3781.40
General Common Gross = 7766.90
Parking Object Area = 0.00
```

Allowed tolerance should follow the line-item model:

```text
±0.01 m²
```

## G. Output

The reconciliation layer should produce two report artifacts:

```text
grouped_report.json
reconciliation_report.json
```

### grouped_report.json

Contains raw grouped BIM rows:

```json
{
  "source_zone_count": 552,
  "source_total_area": 0.0,
  "grouped_rows": []
}
```

### reconciliation_report.json

Contains mapping and validation results:

```json
{
  "grouped_rows_total_area": 0.0,
  "line_item_totals": {},
  "bucket_totals": {},
  "golden_deltas": {},
  "unmapped_grouped_rows": [],
  "review_items": []
}
```

## Boundary with Area Extraction Engine

The BIM Grouped Report Model prepares auditable grouped rows and line-item mapping.

The Area Extraction Engine consumes mapped Zone or line-item records and produces bucket totals.

Boundary:

```text
Raw ZoneRecord[]
↓
BIM Grouped Report
↓
Line Item Mapping
↓
Area Extraction Engine
↓
compute_public_ratio()
```

The grouped report layer must not:

- compute public ratio
- write to Archicad
- modify Property values
- call `SetPropertyValuesOfElements`
- handle GUI concerns
