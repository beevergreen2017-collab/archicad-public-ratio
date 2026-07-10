# ADR-001: Common Area Category Property

## Status

Paused. Superseded for Phase 1 by [ADR-002: Use Existing Co-Ownership Property as Source of Truth](ADR-002-coownership-source-of-truth.md).

## Context

The common-area ratio workflow needs a stable Zone-level classification before any allocation or GUI work. The earlier intended Archicad property was `Common_Area_Category` / `公設分類`.

The `某343戶都更住宅案_V01` BIM model already contains an existing property named `區分所有`. This property is linked to BIM area tables, drawings, and ownership classification workflows.

## Earlier Decision

The earlier Phase 1 plan was to create a dry-run Zone pretag audit around `Common_Area_Category`:

- Read Zone elements from Archicad.
- Classify each Zone from its Zone Name using ordered rules.
- Export an audit CSV for manual review.
- Do not write any Archicad property.

## Current Decision

Do not create `Common_Area_Category` as the primary classification property in Phase 1.

Use read-only audit against existing `區分所有` instead. Public-ratio mapping is a downstream interpretation layer, not the BIM source of truth.

## Safety

- Do not create `Common_Area_Category` for Phase 1 unless a later task explicitly reopens this decision.
- Do not call `SetPropertyValuesOfElements`.
- Do not write any Archicad property.
