# SOP-001: Create Common Area Category Property

## A. Purpose

Create a Zone-level `Common_Area_Category` / `公設分類` property in Archicad.

This property is the fact layer for public-ratio classification. In Phase 1 it is used only to support dry-run planning, audit CSV review, and schema probing. Property write is not open in Phase 1.

## B. Archicad Property Setup Steps

1. Open the target Archicad project.
2. Open Property Manager.
3. Create a new property group:
   - Group name: `Kuma_AI_Office`
4. Create a new property in that group:
   - Internal/API name: `Common_Area_Category`
   - Display name: `公設分類`
   - Availability: Zone
   - Default: `UNCLASSIFIED`
   - Type: Prefer Option Set / Choice
5. If the Archicad API cannot expose the enum schema cleanly, use String as a Phase 1 fallback and keep the same enum text values.
6. Save/apply the Property Manager changes.
7. Do not run any batch property write after setup. Run the read-only schema probe first.

## C. Enum Values

Use these exact ASCII identifiers:

- `MAIN_RESIDENTIAL`
- `MAIN_COMMERCIAL`
- `ATTACHED_BALCONY`
- `ATTACHED_OTHER`
- `LC_ENTRY`
- `LC_ENTRY_NON_FAR`
- `LC_LOBBY`
- `LC_HOA`
- `LC_MEP`
- `GC_PARKING_FLOOR`
- `GC_PUBLIC`
- `GC_OTHER`
- `EXCLUDED`
- `UNCLASSIFIED`

## D. Notes

- Use ASCII for the Internal/API name.
- Use Chinese only for the display name.
- Do not use spaces, full-width symbols, or localized labels as enum identifiers.
- `UNCLASSIFIED` means the Zone has not been classified yet.
- `EXCLUDED` means the Zone is intentionally excluded from public-ratio allocation.
- Property write is not open yet.
- Do not batch-write values before schema probe and manual review.

## E. Verification After Kuma Setup

Host Python:

```text
<host python executable>
```

Run from the `public-ratio` working directory:

```powershell
python scripts/probe_common_area_category_property.py
```

If the probe succeeds, run the dry-run audit:

```powershell
python scripts/batch_pretag_zones.py --rules rules/pretag_rules.yaml --dry-run --output-dir reports
```

## F. Success Criteria

- Archicad connection succeeds.
- Property is found.
- Group, name, and type are readable.
- Zone availability is either readable or clearly reported as not determinable by the API.
- Dry-run audit CSV is produced.
- Summary reports total, HIGH, AMBIGUOUS, UNCLASSIFIED, and Multi_Match counts.
