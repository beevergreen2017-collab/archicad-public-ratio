#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the platform live-read step (P1b).

Reader-agnostic: a fake reader stands in for ACLive/StaticReader. Covers the
stories-only-when-wanted behavior and the transient-unreadable signal.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]   # _platform
sys.path.insert(0, str(ROOT / "src"))

from read_live import read_live  # noqa: E402


def _lb():
    return SimpleNamespace(
        area_property="A", classify_property="C",
        balcony_area_property=[], story_property=None,
        category_property=None, unit_gdl_param=None)


class FakeReader:
    def __init__(self, zones, stories):
        self._zones = zones
        self._stories = stories
        self.stories_calls = 0
        self.read_kwargs = None

    def read_zones(self, *args, **kwargs):
        self.read_kwargs = kwargs
        return list(self._zones)

    def get_stories_map(self):
        self.stories_calls += 1
        return dict(self._stories)


class ReadLiveTests(unittest.TestCase):
    def test_no_stories_when_not_wanted(self):
        r = FakeReader([{"guid": "z1"}], {1: "1F"})
        raw, smap, st = read_live(r, _lb(), False)
        self.assertEqual(len(raw), 1)
        self.assertEqual(smap, {})
        self.assertEqual(r.stories_calls, 0)   # GetStories never touched
        self.assertFalse(st["stories_unreadable"])

    def test_stories_fetched_when_wanted(self):
        r = FakeReader([{"guid": "z1"}], {1: "1F"})
        raw, smap, st = read_live(r, _lb(), True)
        self.assertEqual(smap, {1: "1F"})
        self.assertEqual(r.stories_calls, 1)
        self.assertFalse(st["stories_unreadable"])

    def test_empty_stories_is_unreadable(self):
        r = FakeReader([{"guid": "z1"}], {})
        raw, smap, st = read_live(r, _lb(), True)
        self.assertEqual(smap, {})
        self.assertTrue(st["stories_unreadable"])

    def test_htype_property_none_when_unset(self):
        # public-ratio binding has no htype_property -> projection unchanged
        r = FakeReader([{"guid": "z1"}], {})
        read_live(r, _lb(), False)
        self.assertIn("htype_property", r.read_kwargs)
        self.assertIsNone(r.read_kwargs["htype_property"])

    def test_htype_property_forwarded_when_set(self):
        # unit-mix binding sets it -> read_live forwards it to read_zones
        lb = _lb()
        lb.htype_property = "Group/HType"
        r = FakeReader([{"guid": "z1"}], {})
        read_live(r, lb, False)
        self.assertEqual(r.read_kwargs["htype_property"], "Group/HType")


if __name__ == "__main__":
    unittest.main()
