#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lock the L2-5/L2-7 dump_exclusive_keys collection semantics (offline).

Pins the pure collector: exclusive-only filter, COMPOSITE (story, unit) pairs
(a unit reused across floors yields one pair per floor; only the full pair
dedups), distinct-unit count, empty skip, marker codepoints, and the
resolver<->dump format alignment (unit kept verbatim with the "戶" suffix).
Unit ids carry the suffix read from the rules; class markers are codepoint-
built, so the source stays byte-ASCII.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent / "_platform" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import case_registry_loader as crl  # noqa: E402
import household_mapping_loader as loader  # noqa: E402
import household_mapping_resolver as resolver  # noqa: E402
import dump_exclusive_keys as dek  # noqa: E402

_EXCL = chr(0x5c08) + chr(0x6709) + chr(0x90e8) + chr(0x5206)   # 專有部分
_COMMON = chr(0x5171) + chr(0x7528) + chr(0x90e8) + chr(0x5206)  # 共用部分


class CollectExclusivePairs(unittest.TestCase):
    def setUp(self):
        self.rules = loader.load_rules()
        self.suf = self.rules.patterns[0].suffix   # the "戶" household suffix

    def test_pairs_keep_floor_dedup_only_full_pair(self):
        a1 = "A1" + self.suf
        zones = [
            {"class_value": _EXCL + "X", "story": "2F", "unit": a1},
            {"class_value": _EXCL + "X", "story": "3F", "unit": a1},  # diff floor
            {"class_value": _EXCL + "X", "story": "2F", "unit": a1},  # dup pair
            {"class_value": _COMMON + "Y", "story": "1F", "unit": "P"},  # common
            {"class_value": _EXCL + "X", "story": "4F", "unit": None},   # empty
            {"class_value": None, "story": "5F", "unit": a1},            # no class
        ]
        pairs, distinct, skipped = dek.collect_exclusive_pairs(zones)
        self.assertEqual(distinct, 1)                    # one distinct unit code
        self.assertEqual(len(pairs), 2)                  # but 2F + 3F kept apart
        self.assertEqual({(p["story"], p["unit"]) for p in pairs},
                         {("2F", a1), ("3F", a1)})
        self.assertEqual(skipped, 1)

    def test_pair_unit_aligns_with_resolver_verbatim(self):
        # the BIM unit IS the resolver output; dump keeps it verbatim (suffix)
        bim = resolver.resolve(self.rules, "SA1", "1F")      # SA1戶
        bim_err = resolver.resolve(self.rules, "B1", "1F")   # SB1戶 (erratum)
        zones = [{"class_value": _EXCL + "X", "story": "1F", "unit": bim},
                 {"class_value": _EXCL + "X", "story": "1F", "unit": bim_err}]
        pairs, _, _ = dek.collect_exclusive_pairs(zones)
        units = {p["unit"] for p in pairs}
        self.assertEqual(units, {bim, bim_err})              # verbatim
        self.assertTrue(all(p["unit"].endswith(self.suf) for p in pairs))

    def test_marker_matches_registry_codepoints(self):
        self.assertEqual(dek._EXCLUSIVE_MARKER, _EXCL)

    def test_is_exclusive_predicate(self):
        self.assertTrue(dek._is_exclusive({"class_value": _EXCL + "Z"}))
        self.assertFalse(dek._is_exclusive({"class_value": _COMMON + "Z"}))
        self.assertFalse(dek._is_exclusive({"class_value": None}))

    def test_canonical_drops_sub_anchor_template_exclusive(self):
        # reuse compute.apply_story_filters: a 専有 zone parked BELOW the FS
        # anchor (the 標準層 7~12F template stand-in, story_index < FS) must be
        # dropped, while real-floor 専有 stay - so dump matches compute's
        # canonical count (the live raw 374 -> kept 343 case).
        sf = crl.StoryFilter("min_story_anchor", "FS",
                             {"source": "t", "doc": "t"})
        # FS at index -5; the template story parked at -6 (below FS)
        stories_map = {-5: "FS", -6: "TEMPLATE", 0: "1F", 1: "2F"}
        a1, b1, t1 = "A1", "B1", "T1"
        zones = [
            {"class_value": _EXCL + "X", "story": "1F", "unit": a1,
             "story_index": 0},
            {"class_value": _EXCL + "X", "story": "2F", "unit": b1,
             "story_index": 1},
            {"class_value": _EXCL + "X", "story": "TEMPLATE", "unit": t1,
             "story_index": -6},   # below FS -> dropped by the anchor
        ]
        (pairs, distinct, skipped, kept_total, fstats,
         error) = dek.canonical_exclusive_pairs(zones, stories_map, sf, [], {})
        self.assertIsNone(error)
        self.assertEqual(fstats["anchor_zones"], 1)        # the template zone
        self.assertEqual({(p["story"], p["unit"]) for p in pairs},
                         {("1F", a1), ("2F", b1)})          # template excluded
        self.assertNotIn(("TEMPLATE", t1),
                         {(p["story"], p["unit"]) for p in pairs})
        self.assertEqual(distinct, 2)


if __name__ == "__main__":
    unittest.main()
