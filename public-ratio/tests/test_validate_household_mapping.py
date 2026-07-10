#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lock the L2-4/L2-7 validation harness (composite key) in CI.

Pins the synthetic tally, the PII contract (unmatched is a building/floor
histogram with no raw codes), and the COMPOSITE-KEY fix: a code reused across
floors is distinguished by (story, code), and bare-key membership would
false-pass. Mirrors L2-2's lock pattern.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import household_mapping_loader as loader  # noqa: E402
import household_mapping_resolver as resolver  # noqa: E402
import validate_household_mapping as vhm  # noqa: E402


class SyntheticTally(unittest.TestCase):
    def setUp(self):
        self.rules = loader.load_rules()
        self.pairs = vhm._synth_bim_pairs(self.rules)
        (self.tally, self.erratum, self.hold,
         self.unmatched) = vhm.validate(self.rules, vhm._SYNTH_ROSTER,
                                        self.pairs)

    def test_tally_matches_expected(self):
        self.assertEqual(self.tally, vhm._SYNTH_EXPECTED)

    def test_arithmetic_closes(self):
        t = self.tally
        self.assertEqual(t["matched"] + t["hold"] + t["unmatched"], t["total"])

    def test_erratum_fired_for_store_codes(self):
        self.assertEqual(self.tally["erratum"], 2)
        suf = self.rules.patterns[0].suffix
        codes = {code for _, _, code in self.erratum}
        self.assertEqual(codes, {"SB1" + suf, "SB2" + suf})

    def test_unmatched_is_redacted_histogram(self):
        self.assertEqual(self.tally["unmatched"], 1)
        self.assertEqual(self.unmatched, {("A", "4F"): 1})
        for bucket in self.unmatched:
            self.assertIsInstance(bucket, tuple)
            self.assertEqual(len(bucket), 2)   # (building, floor), not a code


class CompositeKey(unittest.TestCase):
    def setUp(self):
        self.rules = loader.load_rules()
        self.suf = self.rules.patterns[0].suffix

    def test_composite_distinguishes_reused_code(self):
        # same bare code B1 on two floors; BIM has both -> both match
        roster = [{"deed": "B1", "story": "2F"}, {"deed": "B1", "story": "3F"}]
        both = [("2F", "B1" + self.suf), ("3F", "B1" + self.suf)]
        t, _, _, _ = vhm.validate(self.rules, roster, both)
        self.assertEqual((t["matched"], t["unmatched"]), (2, 0))

    def test_composite_catches_floor_specific_miss(self):
        # BIM has B1 only on 2F; the 3F deed row must surface as unmatched
        roster = [{"deed": "B1", "story": "2F"}, {"deed": "B1", "story": "3F"}]
        only_2f = [("2F", "B1" + self.suf)]
        t, _, _, buckets = vhm.validate(self.rules, roster, only_2f)
        self.assertEqual((t["matched"], t["unmatched"]), (1, 1))
        self.assertEqual(buckets, {("B", "3F"): 1})

    def test_bare_membership_would_false_pass(self):
        # the hole the composite fixes: under bare-key membership both rows
        # match even when BIM is missing the 3F household.
        roster = [{"deed": "B1", "story": "2F"}, {"deed": "B1", "story": "3F"}]
        bare_keys = {"B1" + self.suf}   # what the old dedup collapsed to
        bare_matched = sum(
            1 for e in roster
            if resolver.resolve(self.rules, e["deed"], e["story"]) in bare_keys)
        self.assertEqual(bare_matched, 2)   # FALSE pass -> composite is needed

    def test_story_normalized_both_sides(self):
        # full-width floor label on one side still matches (NFKC)
        roster = [{"deed": "A1", "story": chr(0xFF12) + "F"}]   # full-width '2'
        pairs = [("2F", "A1" + self.suf)]
        t, _, _, _ = vhm.validate(self.rules, roster, pairs)
        self.assertEqual(t["matched"], 1)


if __name__ == "__main__":
    unittest.main()
