# Public Ratio Registry

This registry is the canonical source for Public Ratio line item IDs, bucket IDs, and case-level resident-share entries.

## Files

- `public_ratio_buckets.yaml`
- `public_ratio_line_items.yaml`
- `public_ratio_resident_shares.yaml`

## Purpose

The registry defines stable IDs for:

- calculation buckets
- Excel line items
- BIM traceability
- future GUI labels
- future mapping configuration
- registered-share formula inputs

## Current Status

Runtime mapping uses registry metadata for known line item output.

Formula callers must provide a case-specific resident share. There is no default resident-share value.

## Future Usage

Mapping code should eventually read from the registry so that:

- docs and implementation share the same line item IDs
- GUI can display stable labels from canonical metadata
- audit reports can reference line item IDs and bucket IDs
- BIM template properties can use the same identifiers

Resident-share registry entries should be used so that:

- registration-grade cases use `basis: registered`
- every resident-share value is traceable to `source_doc` and `as_of_date`

Only `basis: registered` is supported in the current runtime. Planning-stage
approximation paths were intentionally removed and can be restored from git
history if a future project explicitly needs that workflow.

## Governance

Any change to line item IDs, bucket IDs, or resident-share entries must be reviewed as a data governance change.

Do not rename IDs casually. Add aliases when display names vary by project.
