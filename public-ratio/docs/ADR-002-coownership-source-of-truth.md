# ADR-002: Use Existing Co-Ownership Property as Source of Truth

## Status

Accepted for Public Ratio Phase 1.

## Context

The Archicad model for `某343戶都更住宅案_V01` already contains an existing Zone property named `區分所有`. This property is linked to BIM area tables, drawings, and ownership classification workflows.

Creating a new primary classification property such as `Common_Area_Category` would duplicate classification authority and could diverge from BIM documentation.

## Decision

`區分所有` is the BIM source of truth for ownership/public-ratio source classification.

The public-ratio module will treat its own mapping as a downstream interpretation layer. Phase 1 will only produce read-only audit CSVs that compare current `區分所有` values with suggested values inferred from Zone Name rules.

`Common_Area_Category` is paused and must not be used as the primary Archicad classification property in Phase 1.

## Consequences

- No new Archicad property is required for Phase 1.
- Public-ratio rules suggest values for human review; they do not write to Archicad.
- Kuma remains responsible for manually setting `區分所有` in Archicad.
- Public-ratio calculations must later map `區分所有` values into public-ratio categories as a separate downstream interpretation.

## Safety Rules

- Read-only by default.
- Do not call `SetPropertyValuesOfElements`.
- Do not create or modify Archicad properties.
- Property write requires a separate approval and a dedicated task.
