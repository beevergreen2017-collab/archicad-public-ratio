# Public Ratio

## Module Purpose

`public-ratio` owns BIM Zone audit workflows for public-ratio review. The module is responsible for Zone audit rules, dry-run CSV generation, read-only property probing, and public-ratio calculation logic.

This module must not write to Archicad by default. Archicad writes require a separate task and explicit approval.

## Source of Truth

The BIM source of truth is the existing Zone property `區分所有` (co-ownership). `Common_Area_Category` is not used.

Scope:

- Read existing Zone-level `區分所有`
- Suggest `區分所有` values from Zone Name rules
- Dry-run audit CSV generation for manual review
- No Archicad writes

Decision records:

- [ADR-002: Use Existing Co-Ownership Property as Source of Truth](docs/ADR-002-coownership-source-of-truth.md)
- [ADR-001: Common Area Category Property](docs/ADR-001-common-area-category-property.md) is superseded by ADR-002.

## Co-Ownership Audit

The audit reads Zone data and the existing `區分所有` property from Archicad. If `區分所有` is blank or `---`, it suggests a value from `rules/coownership_pretag_rules.yaml` and writes a UTF-8 BOM CSV for manual review in Archicad.

It does not call `SetPropertyValuesOfElements` and does not modify Archicad.

Run from this module directory, with Archicad open and the target project loaded:

```
python scripts/audit_coownership_zones.py --rules rules/coownership_pretag_rules.yaml --output-dir reports
```

The generated CSV is reviewed manually, and `區分所有` is updated in Archicad where needed. Generated CSV and JSON under `reports/` are runtime artifacts and are not committed.

## Historical Property Schema Probe

The earlier schema probe for `Common_Area_Category` / `公設分類` remains as historical tooling; it is not the source of truth.
