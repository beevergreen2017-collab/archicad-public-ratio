#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the public-ratio live panel core (stdlib unittest only).

Run:  python -X utf8 -m unittest discover -s tests -v   (from panel root)
or:   python -X utf8 tests/test_core.py
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PR_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PR_ROOT, "src"))

import case_registry_loader as registry_loader  # noqa: E402
import compute                                  # noqa: E402
import t3_checks                                # noqa: E402

_FIX = os.path.join(PR_ROOT, "fixtures", "live_panel")
MOCK_REG = os.path.join(_FIX, "mock_demo.json")
CASE_343_REG = os.path.join(_FIX, "case_343.json")
MOCK_ZONES = os.path.join(_FIX, "mock_zones.json")


def load_mock_zones():
    with open(MOCK_ZONES, "r", encoding="utf-8") as f:
        return json.load(f)


class TestRegistryLoader(unittest.TestCase):
    def test_mock_registry_loads(self):
        reg = registry_loader.load(MOCK_REG)
        self.assertEqual(reg.shares.residential, 250)
        self.assertEqual(reg.shares.parking, 750)
        self.assertEqual(reg.shares.denominator, 1000)

    def test_case_343_registry_has_registered_facts(self):
        reg = registry_loader.load(CASE_343_REG)
        self.assertAlmostEqual(reg.registered_areas.exclusive_total,
                               11681.48)
        self.assertEqual(reg.registered_areas.pools["P_COMMUNITY"],
                         {"raw": 7760.53})

    def test_closure_violation_hard_fails(self):
        with open(MOCK_REG, "r", encoding="utf-8") as f:
            raw = json.load(f)
        raw["shares"]["parking"] = 70981  # break closure
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         delete=False) as tf:
            json.dump(raw, tf)
            path = tf.name
        try:
            with self.assertRaises(registry_loader.RegistryError):
                registry_loader.load(path)
        finally:
            os.unlink(path)

    def test_missing_provenance_hard_fails(self):
        with open(MOCK_REG, "r", encoding="utf-8") as f:
            raw = json.load(f)
        del raw["shares"]["provenance"]
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         delete=False) as tf:
            json.dump(raw, tf)
            path = tf.name
        try:
            with self.assertRaises(registry_loader.RegistryError):
                registry_loader.load(path)
        finally:
            os.unlink(path)

    def test_no_defaults_for_missing_shares(self):
        with open(MOCK_REG, "r", encoding="utf-8") as f:
            raw = json.load(f)
        del raw["shares"]["residential"]
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         delete=False) as tf:
            json.dump(raw, tf)
            path = tf.name
        try:
            with self.assertRaises(registry_loader.RegistryError):
                registry_loader.load(path)
        finally:
            os.unlink(path)

    # ---- massing-only registry decouple (no PR shares/golden/tol) ----
    def _massing_only_raw(self, with_flag=True):
        with open(MOCK_REG, "r", encoding="utf-8") as f:
            raw = json.load(f)
        for k in ("shares", "golden", "tolerances", "registered_areas",
                  "story_filter"):
            raw.pop(k, None)
        lb = raw.setdefault("live_binding", {})
        if with_flag:
            lb["massing_per_building"] = True
        else:
            lb.pop("massing_per_building", None)
        return raw

    def _load_raw(self, raw):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8") as tf:
            json.dump(raw, tf)
            path = tf.name
        try:
            return registry_loader.load(path)
        finally:
            os.unlink(path)

    def test_massing_only_registry_loads(self):
        # PR config omitted + massing_per_building=true -> loads, config None.
        reg = self._load_raw(self._massing_only_raw(with_flag=True))
        self.assertIsNone(reg.shares)
        self.assertIsNone(reg.golden)
        self.assertIsNone(reg.tolerances)
        self.assertTrue(reg.live_binding.massing_per_building)

    def test_neither_pr_nor_massing_hard_fails(self):
        # no shares AND no massing flag -> loud RegistryError (gate not weakened)
        with self.assertRaises(registry_loader.RegistryError):
            self._load_raw(self._massing_only_raw(with_flag=False))

    def test_massing_only_pipeline_skips_pr_tail(self):
        # end-to-end: compute must NOT crash on None PR config; bundle.zones is
        # produced (apply_story_filters), PR ratio/checks degrade to None/[].
        sys.path.insert(0, os.path.join(PR_ROOT, os.pardir, "_platform", "src"))
        import live_pipeline
        reg = self._load_raw(self._massing_only_raw(with_flag=True))
        reader = live_pipeline.StaticReader(load_mock_zones(), {})
        raw_zones, smap, st = live_pipeline.read_live(
            reader, reg.live_binding, reg.story_filter is not None)
        bundle = live_pipeline.compute_public_ratio_live(
            raw_zones, smap, st, reg)
        self.assertIsNotNone(bundle.zones)     # kept produced without PR config
        self.assertIsNone(bundle.rr)           # compute_ratio skipped (shares None)
        self.assertEqual(bundle.checks, [])    # t3 skipped (golden None)
        self.assertIsNone(bundle.ratio_trusted)


class TestT3RegistryClosure(unittest.TestCase):
    def test_pass(self):
        reg = registry_loader.load(MOCK_REG)
        r = t3_checks.check_registry_closure(reg)
        self.assertEqual(r.state, t3_checks.PASS)

    def test_grey_when_no_registry(self):
        r = t3_checks.check_registry_closure(None)
        self.assertEqual(r.state, t3_checks.NOT_CONNECTED)

    def test_fail_when_broken_in_memory(self):
        # Two-way self-audit: even if a broken registry sneaks past the
        # loader (e.g. mutated in memory), T3-1 must catch it.
        reg = registry_loader.load(MOCK_REG)
        reg.shares.parking = 70000
        r = t3_checks.check_registry_closure(reg)
        self.assertEqual(r.state, t3_checks.FAIL)


class TestMockEndToEnd(unittest.TestCase):
    """The full green path: synthetic fixture hits the golden ratio."""

    def setUp(self):
        self.reg = registry_loader.load(MOCK_REG)
        self.agg = compute.aggregate_zones(load_mock_zones(),
                                           self.reg.live_binding.pool_map)

    def test_aggregation(self):
        self.assertEqual(self.agg.unclassified_count, 0)
        self.assertAlmostEqual(self.agg.exclusive_total, 8000.0, places=6)
        self.assertAlmostEqual(self.agg.pool_raw["P_SMALL"], 500.0,
                               places=6)

    def test_ratio_hits_golden(self):
        rr = compute.compute_ratio(self.reg, self.agg)
        self.assertIsNotNone(rr.public_ratio)
        self.assertAlmostEqual(rr.public_ratio, 0.20, places=9)
        # share factor must be the registered original value, no magic
        self.assertAlmostEqual(rr.pool_factors["P_COMMUNITY"],
                               250.0 / 1000.0, places=12)
        self.assertAlmostEqual(rr.pool_factors["P_SMALL"], 1.0, places=12)

    def test_all_three_lights_green(self):
        results = t3_checks.run_all(self.reg, self.agg)
        self.assertEqual([r.state for r in results],
                         [t3_checks.PASS] * 3)

    def test_registered_ratio_hits_golden_on_mock(self):
        rr = compute.registered_ratio(self.reg)
        self.assertAlmostEqual(rr["public_ratio"], 0.20, places=9)

    def test_area_chain_fail_on_drift(self):
        zones = load_mock_zones()
        zones[0]["area"] += 1.0  # exceed 0.5 m2 tolerance
        agg = compute.aggregate_zones(zones, self.reg.live_binding.pool_map)
        r = t3_checks.check_area_chain(self.reg, agg)
        self.assertEqual(r.state, t3_checks.FAIL)

    def test_unclassified_zone_blocks_chain_and_golden(self):
        zones = load_mock_zones() + [
            {"guid": "x1", "area": 12.3, "class_value": "MYSTERY"}]
        agg = compute.aggregate_zones(zones, self.reg.live_binding.pool_map)
        self.assertEqual(agg.unclassified_count, 1)
        r2 = t3_checks.check_area_chain(self.reg, agg)
        self.assertEqual(r2.state, t3_checks.FAIL)
        # T3-3 is registry-internal now: unaffected by live state
        r3 = t3_checks.check_ratio_golden(self.reg)
        self.assertEqual(r3.state, t3_checks.PASS)

    def test_golden_fail_on_tampered_registry(self):
        self.reg.golden.public_ratio = 0.3450
        r = t3_checks.check_ratio_golden(self.reg)
        self.assertEqual(r.state, t3_checks.FAIL)


class TestCase343OfflineSemantics(unittest.TestCase):
    """Real (aggregate-only) case registry with registered facts, no live
    model. After the 2026-06-07 golden trace (ADR-003) the golden equals
    the roof-supplement registration truth 34.0590%, so registry-internal
    consistency now holds: T3-1 green; T3-2 grey (no live model);
    T3-3 PASS (registered-implied 34.0590% hits golden 34.0590%). The old
    0.0066 pp FAIL was the un-roof-supplemented golden, now retired."""

    def test_states_offline(self):
        reg = registry_loader.load(CASE_343_REG)
        results = t3_checks.run_all(reg, None)
        self.assertEqual(results[0].state, t3_checks.PASS)
        self.assertEqual(results[1].state, t3_checks.NOT_CONNECTED)
        self.assertEqual(results[2].state, t3_checks.PASS)
        self.assertIn("golden hit", results[2].reason)

    def test_registered_ratio_matches_v_cell(self):
        reg = registry_loader.load(CASE_343_REG)
        rr = compute.registered_ratio(reg)
        self.assertAlmostEqual(rr["public_ratio"],
                               0.3405902793688322, places=7)


class TestBalconyFold(unittest.TestCase):
    def test_balcony_adds_to_exclusive_only_for_main(self):
        pm = {"M": compute.EXCLUSIVE_MAIN, "P": "POOL_X"}
        zones = [
            {"guid": "z1", "area": 40.0, "balcony": 3.0,
             "class_value": "M"},
            {"guid": "z2", "area": 40.0, "class_value": "M"},
            {"guid": "z3", "area": 10.0, "balcony": 99.0,
             "class_value": "P"},
        ]
        agg = compute.aggregate_zones(zones, pm)
        self.assertAlmostEqual(agg.exclusive_main, 80.0)
        self.assertAlmostEqual(agg.exclusive_balcony, 3.0)
        self.assertAlmostEqual(agg.exclusive_total, 83.0)
        self.assertAlmostEqual(agg.pool_raw["POOL_X"], 10.0)


class TestBalconyRefNormalization(unittest.TestCase):
    def _load_with_balcony(self, value):
        with open(MOCK_REG, "r", encoding="utf-8") as f:
            raw = json.load(f)
        raw["live_binding"]["balcony_area_property"] = value
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         delete=False) as tf:
            json.dump(raw, tf)
            path = tf.name
        try:
            return registry_loader.load(path)
        finally:
            os.unlink(path)

    def test_string_becomes_list(self):
        reg = self._load_with_balcony("gdl:TAI_BalcArea")
        self.assertEqual(reg.live_binding.balcony_area_property,
                         ["gdl:TAI_BalcArea"])

    def test_list_kept(self):
        reg = self._load_with_balcony(["gdl:A", "Group/B"])
        self.assertEqual(reg.live_binding.balcony_area_property,
                         ["gdl:A", "Group/B"])

    def test_absent_is_empty_list(self):
        reg = registry_loader.load(MOCK_REG)
        self.assertEqual(reg.live_binding.balcony_area_property, [])

    def test_invalid_type_rejected(self):
        with self.assertRaises(registry_loader.RegistryError):
            self._load_with_balcony(123)


class TestExclusiveBreakdown(unittest.TestCase):
    def test_grouping_and_totals(self):
        pm = {"M": compute.EXCLUSIVE_MAIN, "P": "POOL_X"}
        zones = [
            {"guid": "a", "area": 10.0, "balcony": 2.0,
             "story": "1F", "unit": "A1", "class_value": "M"},
            {"guid": "b", "area": 5.0, "story": "1F", "unit": "A2",
             "class_value": "M"},
            {"guid": "c", "area": 7.0, "story": "2F", "unit": "A1",
             "class_value": "M"},
            {"guid": "d", "area": 99.0, "story": "1F", "unit": "X",
             "class_value": "P"},
        ]
        order, bd = compute.exclusive_breakdown(zones, pm)
        self.assertEqual(order, ["1F", "2F"])
        self.assertAlmostEqual(bd["1F"]["main"], 15.0)
        self.assertAlmostEqual(bd["1F"]["balcony"], 2.0)
        self.assertEqual(bd["1F"]["units"]["A1"]["count"], 1)
        self.assertAlmostEqual(bd["2F"]["main"], 7.0)
        self.assertNotIn("X", bd["1F"]["units"])


class TestFilterZones(unittest.TestCase):
    Z = [
        {"guid": "a", "area": 28.62, "balcony": 3.03, "story": "7F",
         "category": "\u4f4f\u5b85", "class_value": "M"},
        {"guid": "b", "area": 28.62, "balcony": 3.03,
         "story": "STD", "category": "\u4f4f\u5b85", "class_value": "M"},
        {"guid": "c", "area": 2.81, "story": "7F",
         "category": "BALC", "class_value": "M"},
    ]

    def test_whitespace_insensitive_matching(self):
        zones = [{"guid": "x", "area": 5.0, "story": "STD ",
                  "category": " B-1", "class_value": "M"}]
        kept, st = compute.filter_zones(zones, ["STD"], {})
        self.assertEqual(len(kept), 0)
        self.assertEqual(st["story_zones"], 1)
        kept, st = compute.filter_zones(zones, [], {"B-1": "EXCLUDED"})
        self.assertEqual(len(kept), 0)
        self.assertEqual(st["category_zones"], 1)

    def test_story_exclusion_drops_stamp_balcony_too(self):
        kept, st = compute.filter_zones(self.Z, ["STD"], {})
        self.assertEqual(len(kept), 2)
        self.assertEqual(st["story_zones"], 1)
        self.assertAlmostEqual(st["story_area"], 28.62)
        agg = compute.aggregate_zones(kept, {"M": compute.EXCLUSIVE_MAIN})
        self.assertAlmostEqual(agg.exclusive_balcony, 3.03)

    def test_category_exclusion_removes_balcony_zone_area(self):
        kept, st = compute.filter_zones(self.Z, ["STD"],
                                        {"BALC": "EXCLUDED"})
        self.assertEqual(len(kept), 1)
        self.assertAlmostEqual(st["category_area"], 2.81)
        agg = compute.aggregate_zones(kept, {"M": compute.EXCLUSIVE_MAIN})
        self.assertAlmostEqual(agg.exclusive_main, 28.62)
        self.assertAlmostEqual(agg.exclusive_balcony, 3.03)

    def test_loader_rejects_unknown_override_target(self):
        with open(MOCK_REG, "r", encoding="utf-8") as f:
            raw = json.load(f)
        raw["live_binding"]["category_overrides"] = {
            "property": "X", "map": {"BALC": "POOL_X"}}
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         delete=False) as tf:
            json.dump(raw, tf)
            path = tf.name
        try:
            with self.assertRaises(registry_loader.RegistryError):
                registry_loader.load(path)
        finally:
            os.unlink(path)


class TestPoolBreakdown(unittest.TestCase):
    def test_groups_pools_by_story(self):
        pm = {"M": compute.EXCLUSIVE_MAIN, "C": "P_X", "D": "P_Y"}
        zones = [
            {"guid": "a", "area": 10.0, "story": "B1", "class_value": "C"},
            {"guid": "b", "area": 4.0, "story": "B1", "class_value": "C"},
            {"guid": "c", "area": 7.0, "story": "1F", "class_value": "C"},
            {"guid": "d", "area": 3.0, "story": "1F", "class_value": "D"},
            {"guid": "e", "area": 99.0, "story": "1F",
             "class_value": "M"},
        ]
        bd = compute.pool_breakdown(zones, pm)
        self.assertEqual(set(bd), {"P_X", "P_Y"})
        self.assertAlmostEqual(bd["P_X"]["area"], 21.0)
        self.assertEqual(bd["P_X"]["story_order"], ["B1", "1F"])
        self.assertAlmostEqual(bd["P_X"]["stories"]["B1"]["area"], 14.0)
        self.assertEqual(bd["P_Y"]["count"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
