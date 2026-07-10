# archicad-public-ratio

Compute the Taiwan public-area ratio (公設比) and related regulatory area
metrics directly from Archicad BIM geometry, instead of by hand in Excel.

Given a classified Archicad model -- zones tagged by common-area category and
co-ownership -- the engine derives the exclusive / limited-common /
general-common / parking area breakdown, applies the parking-common
adjustment, and reports the public-area ratio against the registered figures.
A two-way self-audit re-checks closure independently and fails loud on any
mismatch rather than inventing a number.

## Case study: a 343-unit urban renewal project (Taipei)

The worked example is a 343-unit urban-renewal residential complex in
Taipei, published under the pseudonymous case id `case_343`. Figures are
real aggregates; the case identity is pseudonymised. Only aggregate figures are included in this repository; no
per-unit or per-zone raw records are published.

The registry records two measurement bases side by side and never
cross-validates them, because they answer different questions: the BIM basis
and the registered-permit basis. The small gap between the two is a
convention-conversion difference between the bases, not an error. The exact
figures live in `public-ratio/fixtures/live_panel/case_343.json`.

## Layout

- `public-ratio/` -- the calculation engine and its assets
  - `src/` -- area extraction, bucket aggregation, the public-ratio compute,
    and the registered-share loader (the single hard gate for registered facts)
  - `registry/` -- bucket / line-item / resident-share definitions (YAML)
  - `rules/` -- pre-tagging and household-mapping rules (YAML)
  - `docs/` -- architecture decision records and the current calculation specs
  - `tests/` -- golden-fixture and contract tests
- `_platform/` -- shared helpers (live-read, registry-path resolution, result
  sidecar) used by the engine

## Requirements

- Python 3.9+
- `PyYAML`
- `pytest` (for the test suite)
- The **Archicad Python API** (`archicad`), required only for the live-read
  path; install it per Graphisoft's instructions. The calculation and test
  paths run without a live Archicad connection.

## Running the tests

    pip install -r requirements.txt
    pytest

## License

[MIT](LICENSE) -- Copyright (c) 2026 KumaDesign.
