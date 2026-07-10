# SPEC-PUBLIC-RATIO-CALC-05: Excel Reconciliation Layer

## Status

Draft specification. No engine, mapping, or fixture changes in this document.

## A. Registration-Grade Excel Buckets

The source registration workbook for the active project defines the calculation buckets that the Public Ratio Engine must reproduce:

- `Private`
- `Limited Common`
- `General Common`
- `Parking`

Golden bucket totals:

```text
Private = 11681.48
Limited Common = 3781.40
General Common Gross = 7766.90
Parking Object Area = 0.00
```

## B. Excel Line Item Inventory

Initial Excel line-item mapping:

| Excel Line Item | Bucket | Confidence | Notes |
|---|---|---|---|
| 住宅 | Private | High | Main residential private area. |
| 陽臺 | Private | High | Treated as private in the current golden fixture interpretation. |
| 店鋪診所 | Private | High | Main commercial / clinic private area. |
| 共同出入空間 | Limited Common | High | Shared circulation / access. |
| 共同出入空間(不計容) | Limited Common | Medium | Shared circulation; FAR status should not decide ownership bucket by itself. |
| 共同出入空間(梯廳) | Limited Common | High | Lift hall / circulation. |
| 管委會使用空間 | General Common | Medium | Needs workbook confirmation; likely general common. |
| 機電設備空間 | Limited Common | Medium | Current extraction treats as Limited Common, but project convention may differ. |
| 公共使用空間 | General Common | High | General common area. |
| 停車空間 | Parking | High | Parking bucket; later parking adjustment applies. |

This table is the start of the Excel reconciliation model. It should be updated from the actual workbook rows before changing production mapping.

## C. BIM Counterpart Fields

Candidate BIM fields for mapping Excel line items:

- `Zone Name`
- `Category`
- `區分所有`
- `Story`
- `Area`

### Field Roles

| BIM Field | Role | Limitation |
|---|---|---|
| Zone Name | Primary semantic match to Excel line item. | Missing names and variant labels require fallback. |
| Category | Useful fallback such as `J-1`, `H-2`, `O-5`. | Category alone cannot distinguish all Excel buckets. |
| 區分所有 | BIM ownership source of truth. | Does not directly map to public-ratio buckets. |
| Story | Context for unusual rows, parking, roof, or basement cases. | Current export may read elevation-like values; source needs correction. |
| Area | Numeric total for reconciliation. | Must be checked against Excel area schedule. |

## D. Reconciliation Layer

The reconciliation layer sits between raw BIM extraction and area bucket extraction:

```text
ZoneRecord
↓
Reconciliation Rule
↓
Bucket
```

Responsibilities:

- Match BIM Zone records to Excel line-item concepts.
- Preserve the original BIM fields for audit.
- Produce a bucket decision with reason and confidence.
- Flag conflicts between `區分所有`, `Zone Name`, `Category`, and Excel interpretation.
- Keep public-ratio calculation independent from Archicad and Excel file parsing.

The reconciliation layer must be explicit. It should not assume that `區分所有 = 全部共有` always means `General Common`.

## E. Validation Strategy

The reconciliation layer must pass the registration-grade fixture totals:

```text
Private = 11681.48
Limited Common = 3781.40
General Common Gross = 7766.90
Resident Share = 0.29020
```

Allowed area tolerance:

```text
±0.01 m² per bucket
```

Validation should include:

- Zone-level mapping report.
- Grouped totals by Excel line item.
- Grouped totals by final bucket.
- Diff against golden bucket totals.

## F. Known Gaps

### 全部共有

`全部共有` cannot be mapped directly to one calculation bucket. It may include:

- Limited Common
- General Common
- Parking-related common area
- Project-specific common spaces

The workbook must define how each `全部共有` line item is split.

### 一部共有

`一部共有` likely requires building/segment/unit-scope logic. The extraction layer must know:

- Which building or ownership group the area belongs to.
- Whether it maps to Limited Common or a special allocation class.
- How Excel aggregates it.

### 停車空間

Parking should remain an independent `Parking` bucket until the parking adjustment model is formalized.

Open questions:

- Is all `停車空間` included in Parking Area?
- Does parking registration area come from BIM, Excel, or manual entry?
- Are there non-`O-5` parking-related Zones?

## Next Mapping Engine Strategy

1. Build an Excel line-item fixture for the active registration-grade project.
2. Create a grouped BIM report by `Zone Name + Category + 區分所有`.
3. Map each grouped BIM row to an Excel line item.
4. Only after the grouped reconciliation passes should `extract_area_buckets()` be revised.
5. Keep `compute_public_ratio()` unchanged; it consumes validated bucket totals only.
