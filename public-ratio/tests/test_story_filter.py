#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""story_filter: name-blacklist -> FS-anchor whitelist switch (ADR-004).

Anchor stored by NAME, resolved at runtime from the GetStories table
(NFKC + trim exact match). Keep zones whose home story index is at/above
the anchor (FS). Anchor not found = loud failure. Coexists with the legacy
name blacklist by intersection. Absent node -> fallback blacklist.

These tests inject a synthetic stories map and synthetic zones (with
story_index), so nothing here touches Archicad.
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PR_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PR_ROOT, "src"))

import compute  # noqa: E402
import case_registry_loader as registry_loader  # noqa: E402

MOCK_REG = os.path.join(PR_ROOT, "fixtures", "live_panel", "mock_demo.json")

# Office convention: home story >= -5. FS. Below FS = non-building layers
# (templates, calc drawings, empty layers, junk).
STORIES = {
    1: "1F", 2: "2F", -5: "FS",
    -6: "TEMPLATE 7-12F", -7: "CALC DRAWING",
    -8: "EMPTY", -9: "JUNK LAYER",
}
POOL_MAP = {"MAIN": compute.EXCLUSIVE_MAIN, "COMM": "P_X"}

# at/above FS = real building zones; below FS = junk to be excluded.
ZONES = [
    {"guid": "a", "area": 100.0, "story": "1F", "story_index": 1,
     "class_value": "MAIN"},
    {"guid": "b", "area": 80.0, "story": "2F", "story_index": 2,
     "class_value": "MAIN"},
    {"guid": "c", "area": 50.0, "story": "FS", "story_index": -5,
     "class_value": "COMM"},
    {"guid": "t", "area": 999.0, "story": "TEMPLATE 7-12F",
     "story_index": -6, "class_value": "MAIN"},
    {"guid": "d", "area": 888.0, "story": "CALC DRAWING",
     "story_index": -7, "class_value": "MAIN"},
    {"guid": "e", "area": 777.0, "story": "EMPTY", "story_index": -8,
     "class_value": "COMM"},
    {"guid": "j", "area": 666.0, "story": "JUNK LAYER", "story_index": -9,
     "class_value": "MAIN"},
]
BELOW_FS_NAMES = ["TEMPLATE 7-12F", "CALC DRAWING", "EMPTY", "JUNK LAYER"]


def _sf(anchor="FS"):
    return registry_loader.StoryFilter(
        "min_story_anchor", anchor,
        {"source": "office_convention", "doc": "test", "date": "2026-06-07"})


def _agg_fields(agg):
    return (agg.exclusive_main, agg.exclusive_balcony,
            dict(agg.pool_raw), agg.unclassified_count)


class TestAnchorResolution(unittest.TestCase):
    def test_nfkc_and_whitespace_variant_hits(self):
        # full-width "FS" with stray spaces, built via chr() so this file
        # stays byte-pure ASCII; NFKC + trim must still match "FS".
        fullwidth = " " + chr(0xFF26) + chr(0xFF33) + " "
        stories = {1: "1F", -5: fullwidth}
        self.assertEqual(compute.resolve_anchor_index(stories, "FS"), -5)

    def test_plain_match_and_miss(self):
        self.assertEqual(compute.resolve_anchor_index(STORIES, "FS"), -5)
        self.assertIsNone(compute.resolve_anchor_index(STORIES, "B3"))


class TestLoudFailure(unittest.TestCase):
    def test_anchor_absent_fails_loud_never_silent(self):
        stories_without_fs = {1: "1F", 2: "2F"}
        kept, stats, err = compute.apply_story_filters(
            ZONES, stories_without_fs, _sf("FS"), [], None)
        self.assertIsNotNone(err)              # loud, not silent
        self.assertIn("FS", err)               # names the anchor
        self.assertIn("anchor story not found", err)
        self.assertIsNone(kept)                # NOT a keep-all


class TestFallbackBlacklist(unittest.TestCase):
    def test_no_story_filter_is_byte_identical_to_filter_zones(self):
        blacklist = ["TEMPLATE 7-12F", "CALC DRAWING"]
        kept_a, stats_a, err = compute.apply_story_filters(
            ZONES, {}, None, blacklist, None)
        kept_b, stats_b = compute.filter_zones(ZONES, blacklist, None)
        self.assertIsNone(err)
        self.assertEqual([z["guid"] for z in kept_a],
                         [z["guid"] for z in kept_b])
        for k in ("story_zones", "story_area",
                  "category_zones", "category_area"):
            self.assertEqual(stats_a[k], stats_b[k])


class TestIntersection(unittest.TestCase):
    def test_anchor_then_blacklist_intersect(self):
        # blacklist names "2F" - a layer ABOVE the anchor; intersection
        # must still drop it (escape hatch for junk above FS).
        kept, stats, err = compute.apply_story_filters(
            ZONES, STORIES, _sf("FS"), ["2F"], None)
        self.assertIsNone(err)
        self.assertEqual({z["guid"] for z in kept}, {"a", "c"})
        self.assertEqual(stats["anchor_zones"], 4)   # t, d, e, j below FS
        self.assertEqual(stats["story_zones"], 1)    # 2F by blacklist


class TestEquivalenceRegression(unittest.TestCase):
    """Core: a complete blacklist and the anchor produce byte-identical
    aggregates; the anchor additionally catches a below-FS junk layer that
    an incomplete blacklist silently lets through."""

    def _agg(self, story_filter, blacklist):
        kept, stats, err = compute.apply_story_filters(
            ZONES, STORIES, story_filter, blacklist, None)
        self.assertIsNone(err)
        return compute.aggregate_zones(kept, POOL_MAP)

    def test_complete_blacklist_equals_anchor(self):
        agg_blacklist = self._agg(None, BELOW_FS_NAMES)
        agg_anchor = self._agg(_sf("FS"), [])
        self.assertEqual(_agg_fields(agg_anchor),
                         _agg_fields(agg_blacklist))
        # both keep exactly the real building zones
        self.assertAlmostEqual(agg_anchor.exclusive_main, 180.0)
        self.assertAlmostEqual(agg_anchor.pool_raw["P_X"], 50.0)

    def test_anchor_catches_what_incomplete_blacklist_misses(self):
        incomplete = ["TEMPLATE 7-12F", "CALC DRAWING", "EMPTY"]  # no JUNK
        agg_polluted = self._agg(None, incomplete)
        agg_anchor = self._agg(_sf("FS"), [])
        # incomplete blacklist silently lets the -9 junk MAIN zone (666)
        # pollute the exclusive total; the anchor excludes it.
        self.assertAlmostEqual(agg_polluted.exclusive_main, 846.0)
        self.assertAlmostEqual(agg_anchor.exclusive_main, 180.0)
        self.assertNotEqual(_agg_fields(agg_polluted),
                            _agg_fields(agg_anchor))


def _load_mock_with_story_filter(node):
    raw = json.loads(open(MOCK_REG, encoding="utf-8").read())
    if node is None:
        raw.pop("story_filter", None)
    else:
        raw["story_filter"] = node
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as tf:
        json.dump(raw, tf)
        path = tf.name
    try:
        return registry_loader.load(path)
    finally:
        os.unlink(path)


class TestLoaderParse(unittest.TestCase):
    PROV = {"source": "office_convention", "doc": "d", "date": "2026-06-07"}

    def test_node_parsed(self):
        reg = _load_mock_with_story_filter(
            {"mode": "min_story_anchor", "anchor_name": "FS",
             "provenance": self.PROV})
        self.assertIsNotNone(reg.story_filter)
        self.assertEqual(reg.story_filter.mode, "min_story_anchor")
        self.assertEqual(reg.story_filter.anchor_name, "FS")

    def test_absent_is_none(self):
        self.assertIsNone(_load_mock_with_story_filter(None).story_filter)

    def test_unknown_mode_raises(self):
        with self.assertRaises(registry_loader.RegistryError):
            _load_mock_with_story_filter(
                {"mode": "max_story", "anchor_name": "FS",
                 "provenance": self.PROV})

    def test_blank_anchor_raises(self):
        with self.assertRaises(registry_loader.RegistryError):
            _load_mock_with_story_filter(
                {"mode": "min_story_anchor", "anchor_name": "  ",
                 "provenance": self.PROV})

    def test_missing_provenance_raises(self):
        with self.assertRaises(registry_loader.RegistryError):
            _load_mock_with_story_filter(
                {"mode": "min_story_anchor", "anchor_name": "FS"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
