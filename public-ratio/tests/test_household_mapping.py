#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L2 household-mapping loader + resolver tests (ADR L2-1).

Synthetic representative codes only - NO deed roster, NO per-household data.
The "戶" suffix is read from the loaded rules (never hard-coded here), and
full-width probes are built from codepoints, so this source stays byte-ASCII.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from household_mapping_loader import load_rules  # noqa: E402
from household_mapping_resolver import resolve, HOLD  # noqa: E402


def _write(tmp, text):
    p = os.path.join(tmp, "r.yaml")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


# Minimal valid rules (ASCII suffix) for validation-failure mutations.
_GOOD = """\
schema_version: "L2-1.1"
normalize: NFKC
resolution_order: [explicit, pattern, hold]
patterns:
  - id: identity_plus_hu
    priority: 50
    transform: append_suffix
    suffix: "X"
    provenance: {source: t, doc: t}
explicit:
  - id: sb_store_deed_errata
    priority: 10
    transform: to_canonical_then_append
    match: {deed_pattern: "^B([1-5])$", floor: "1F"}
    to_canonical: "SB{n}"
    suffix: "X"
    provenance: {source: t, doc: t}
holds: []
"""


class LoaderTests(unittest.TestCase):
    def test_shipped_rules_load_with_five_sections(self):
        r = load_rules()
        self.assertEqual(r.schema_version, "L2-1.1")
        self.assertEqual(r.normalize, "NFKC")
        self.assertEqual(list(r.resolution_order), ["explicit", "pattern",
                                                    "hold"])
        self.assertTrue(r.patterns)        # identity_plus_hu
        self.assertTrue(r.explicit)        # sb_store_deed_errata
        self.assertEqual(r.holds, ())      # empty today (專有 hold resolved)
        # both rule kinds carry an explicit, named transform (symmetry)
        self.assertEqual(r.patterns[0].transform, "append_suffix")
        self.assertEqual(r.explicit[0].transform, "to_canonical_then_append")

    def test_ids_unique_across_sections(self):
        r = load_rules()
        ids = ([p.id for p in r.patterns] + [e.id for e in r.explicit]
               + [h.get("id") for h in r.holds])
        self.assertEqual(len(ids), len(set(ids)))

    def test_duplicate_id_across_sections_raises(self):
        bad = _GOOD.replace("id: sb_store_deed_errata",
                            "id: identity_plus_hu")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                load_rules(_write(d, bad))

    def test_bad_normalize_raises(self):
        bad = _GOOD.replace("normalize: NFKC", "normalize: NFKD")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                load_rules(_write(d, bad))

    def test_unknown_resolution_stage_raises(self):
        bad = _GOOD.replace("[explicit, pattern, hold]",
                            "[explicit, pattern, bogus]")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                load_rules(_write(d, bad))

    def test_missing_provenance_raises(self):
        bad = _GOOD.replace("    provenance: {source: t, doc: t}\nholds: []",
                            "holds: []")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                load_rules(_write(d, bad))

    def test_unknown_transform_raises(self):
        bad = _GOOD.replace("transform: to_canonical_then_append",
                            "transform: bogus_transform")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                load_rules(_write(d, bad))

    def test_to_canonical_without_placeholder_raises(self):
        # to_canonical_then_append must carry a {n} placeholder
        bad = _GOOD.replace('to_canonical: "SB{n}"', 'to_canonical: "SB"')
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                load_rules(_write(d, bad))


class ResolverTests(unittest.TestCase):
    def setUp(self):
        self.r = load_rules()
        # household suffix straight from the data layer (the "戶" char)
        self.suf = self.r.patterns[0].suffix

    def test_sa_store_identity(self):
        # SA is already canonical; identity must NOT double-prefix to SSA1
        self.assertEqual(resolve(self.r, "SA1", "1F"), "SA1" + self.suf)

    def test_residential_identity(self):
        self.assertEqual(resolve(self.r, "A1", "5F"), "A1" + self.suf)

    def test_b1_1f_erratum_to_sb1(self):
        self.assertEqual(resolve(self.r, "B1", "1F"), "SB1" + self.suf)

    def test_b1_12f_identity_floor_gate(self):
        # erratum is floor-gated to 1F; 12F B1 is residential -> identity
        self.assertEqual(resolve(self.r, "B1", "12F"), "B1" + self.suf)

    def test_explicit_priority_beats_pattern(self):
        # B3@1F would identity to B3+suffix, but explicit (priority 10) wins
        self.assertEqual(resolve(self.r, "B3", "1F"), "SB3" + self.suf)

    def test_nfkc_fullwidth_code_and_floor_normalize(self):
        fw_code = chr(0xFF22) + chr(0xFF11)   # full-width 'B1'
        self.assertEqual(resolve(self.r, fw_code, "1F"), "SB1" + self.suf)
        fw_floor = chr(0xFF11) + "F"          # full-width '1' + 'F'
        self.assertEqual(resolve(self.r, "B2", fw_floor), "SB2" + self.suf)

    def test_unmappable_is_hold(self):
        self.assertIs(resolve(self.r, "", "1F"), HOLD)
        self.assertIs(resolve(self.r, "   ", "1F"), HOLD)


if __name__ == "__main__":
    unittest.main()
