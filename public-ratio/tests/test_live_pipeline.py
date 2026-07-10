#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""live_pipeline: the shared gather+compute orchestration and the Option C
result sidecar (ADR-005 D4/D7).

Reader injection (StaticReader) keeps these tests Archicad-free. The
synthetic mock_demo case (golden 0.20) exercises the full pipeline; the
faithful-extraction check asserts the bundle equals calling compute
directly, which is the unit-level half of B2's "panel value unchanged"
gate (the live 0.341523 byte-identical run is the panel/B5 half).
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PR_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PR_ROOT, "src"))
sys.path.insert(0, os.path.join(os.path.dirname(PR_ROOT), "_platform", "src"))

import compute  # noqa: E402
import t3_checks  # noqa: E402
import live_pipeline  # noqa: E402
import case_registry_loader as registry_loader  # noqa: E402

FIX = os.path.join(PR_ROOT, "fixtures", "live_panel")
MOCK_REG = os.path.join(FIX, "mock_demo.json")
MOCK_ZONES = os.path.join(FIX, "mock_zones.json")


def load_mock_zones():
    with open(MOCK_ZONES, "r", encoding="utf-8") as f:
        return json.load(f)


class TestGatherAndCompute(unittest.TestCase):
    def setUp(self):
        self.reg = registry_loader.load(MOCK_REG)
        self.reader = live_pipeline.StaticReader(load_mock_zones(), {})

    def test_faithful_extraction_equals_direct_compute(self):
        bundle = live_pipeline.gather_and_compute(self.reg, self.reader)
        self.assertIsNone(bundle.error)
        # same numbers as calling compute directly on the same zones
        agg = compute.aggregate_zones(load_mock_zones(),
                                      self.reg.live_binding.pool_map)
        direct = compute.compute_ratio(self.reg, agg).public_ratio
        self.assertAlmostEqual(bundle.rr.public_ratio, direct, places=12)
        self.assertAlmostEqual(bundle.rr.public_ratio, 0.20, places=9)
        self.assertEqual([c.state for c in bundle.checks],
                         [t3_checks.PASS] * 3)
        self.assertEqual(bundle.total_zones, len(load_mock_zones()))

    def test_sidecar_dict_shape(self):
        d = live_pipeline.gather_and_compute(
            self.reg, self.reader).to_sidecar_dict()
        self.assertAlmostEqual(d["public_ratio"], 0.20, places=9)
        self.assertAlmostEqual(d["public_ratio_percent"], 20.0, places=6)
        # mock has zero unclassified -> the panel shows the number, so the
        # sidecar gate must agree.
        self.assertIs(d["ratio_trusted"], True)
        self.assertEqual(len(d["lights"]), 3)
        self.assertEqual(d["lights"][0]["tier"], "T3")
        self.assertIn("filtered_below", d["filter"])
        self.assertIn("category_excluded", d["filter"])
        self.assertEqual(d["zone_counts"]["total"], len(load_mock_zones()))
        self.assertIsNone(d["error"])


class TestAnchorLoudFail(unittest.TestCase):
    def _reg_with_story_filter(self):
        raw = json.loads(open(MOCK_REG, encoding="utf-8").read())
        raw["story_filter"] = {
            "mode": "min_story_anchor", "anchor_name": "FS",
            "provenance": {"source": "office_convention", "doc": "t",
                           "date": "2026-06-08"}}
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         delete=False) as tf:
            json.dump(raw, tf)
            path = tf.name
        try:
            return registry_loader.load(path)
        finally:
            os.unlink(path)

    def test_anchor_genuinely_absent_is_anchor_not_found(self):
        reg = self._reg_with_story_filter()
        # stories present (1F) but no FS -> genuine "anchor not found"
        reader = live_pipeline.StaticReader(load_mock_zones(), {1: "1F"})
        bundle = live_pipeline.gather_and_compute(reg, reader)
        self.assertIsNotNone(bundle.error)
        self.assertIn("anchor story not found", bundle.error)
        self.assertIn("FS", bundle.error)
        self.assertIsNone(bundle.rr)
        d = bundle.to_sidecar_dict()
        self.assertIsNone(d["public_ratio"])
        self.assertIs(d["ratio_trusted"], False)

    def test_empty_stories_is_read_failure_not_anchor_absent(self):
        reg = self._reg_with_story_filter()
        # empty stories table while story_filter set = GetStories/Tapir read
        # failure, must be distinct from "anchor not found" (B requirement)
        reader = live_pipeline.StaticReader(load_mock_zones(), {})
        bundle = live_pipeline.gather_and_compute(reg, reader)
        self.assertIsNotNone(bundle.error)
        self.assertIn("could not read", bundle.error)
        self.assertNotIn("anchor story not found", bundle.error)
        self.assertIsNone(bundle.rr)
        self.assertIs(bundle.to_sidecar_dict()["ratio_trusted"], False)


class TestPublishSidecar(unittest.TestCase):
    def test_atomic_ascii_envelope(self):
        reg = registry_loader.load(MOCK_REG)
        bundle = live_pipeline.gather_and_compute(
            reg, live_pipeline.StaticReader(load_mock_zones(), {}))
        with tempfile.TemporaryDirectory() as d:
            path = live_pipeline.publish_result_sidecar(
                d, reg.case_id, bundle,
                "2026-06-08T16:00:00+08:00", model_hint="unit-test")
            raw = open(path, "rb").read()
            self.assertEqual(sum(1 for x in raw if x > 127), 0)  # ASCII
            payload = json.loads(raw.decode("ascii"))
            self.assertEqual(payload["schema_version"],
                             live_pipeline.SCHEMA_VERSION)
            self.assertEqual(payload["case_id"], "mock_demo")
            self.assertEqual(payload["computed_at"],
                             "2026-06-08T16:00:00+08:00")
            self.assertEqual(payload["model_hint"], "unit-test")
            self.assertAlmostEqual(payload["public_ratio"], 0.20, places=9)
            self.assertTrue(path.replace("\\", "/").endswith(
                "published/mock_demo.result.json"))
            # no stray temp file left behind
            self.assertEqual(
                [n for n in os.listdir(os.path.dirname(path))
                 if n.endswith(".tmp")], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
