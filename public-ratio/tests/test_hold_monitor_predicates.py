#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lock the L2-2 hold-monitor predicate semantics.

find_unfilled_household_zones.py is now a permanent monitor; if its 共用部分
exclusion silently broke it would report ~337 false holds. Stage 3 is a
one-shot live check and cannot guard that, so these tests pin _is_common /
_empty (and the marker codepoints) here. Marker built from codepoints so the
source stays byte-ASCII.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent / "_platform" / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import find_unfilled_household_zones as mon  # noqa: E402

# 共用部分 - must equal the script's marker; the codepoints also match the
# registry class values (case_343.json), verified at L2-2.
_COMMON = chr(0x5171) + chr(0x7528) + chr(0x90e8) + chr(0x5206)


class EmptyPredicate(unittest.TestCase):
    def test_empty_values(self):
        self.assertTrue(mon._empty(None))
        self.assertTrue(mon._empty(""))
        self.assertTrue(mon._empty("   "))

    def test_nonempty_values(self):
        self.assertFalse(mon._empty("SA1"))
        self.assertFalse(mon._empty("A1"))


class IsCommonPredicate(unittest.TestCase):
    def test_common_class_is_common(self):
        self.assertTrue(mon._is_common({"class_value": _COMMON + "X"}))

    def test_exclusive_class_not_common(self):
        self.assertFalse(mon._is_common({"class_value": "exclusive"}))

    def test_none_class_not_common(self):
        self.assertFalse(mon._is_common({"class_value": None}))

    def test_marker_matches_registry_codepoints(self):
        # locks the ASCII-built marker against silent codepoint drift
        self.assertEqual(mon._COMMON_MARKER, _COMMON)


if __name__ == "__main__":
    unittest.main()
