#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Task B: T3-2 per-item area-chain tolerance (Kuma ruling 2026-06-07:
policy per_item_abs, multiplier x1.5, no floor).

The case_343 sanitized fixture carries t3_2_tolerances (final 2026-06-07
recon diff x1.5). We synthesize a live aggregate equal to registered +
the known license-vs-registration diffs, so each per-item gap sits just
inside its x1.5 tolerance; then we perturb one pool past tolerance, and
finally drop the node to confirm fallback to the single 0.5 m2 dial.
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
import compute  # noqa: E402
import t3_checks  # noqa: E402

CASE_343_REG = os.path.join(PR_ROOT, "fixtures", "live_panel", "case_343.json")

# Final 2026-06-07 recon BIM - registered diffs (m2) per figure. Each
# item tolerance = abs(diff) x 1.5, so registered + diff is always inside.
DIFFS = {
    "exclusive_main": -127.97,
    "exclusive_balcony": 27.34,
    "P_A_BIG": -19.08,
    "P_A_SMALL": -4.98,
    "P_B_BIG": 1.12,
    "P_B_SMALL": -5.99,
    "P_COMMUNITY": 6.37,
}


def _within_tolerance_aggregate(reg, diffs=None):
    """LiveAggregate = registered figures + diffs (default = known diffs)."""
    d = dict(DIFFS)
    if diffs:
        d.update(diffs)
    ra = reg.registered_areas
    pool_raw = {}
    for pool_key, entry in ra.pools.items():
        pool_raw[pool_key] = entry["raw"] + d.get(pool_key, 0.0)
    return compute.LiveAggregate(
        exclusive_main=ra.exclusive_main + d["exclusive_main"],
        exclusive_balcony=ra.exclusive_balcony + d["exclusive_balcony"],
        pool_raw=pool_raw,
        zone_count=99,
        unclassified_count=0,
    )


class TestPerItemTolerance(unittest.TestCase):
    def test_all_items_within_tolerance_is_green(self):
        reg = registry_loader.load(CASE_343_REG)
        self.assertIsNotNone(reg.t3_2_tolerances)
        self.assertEqual(reg.t3_2_tolerances.policy, "per_item_abs")
        agg = _within_tolerance_aggregate(reg)
        r = t3_checks.check_area_chain(reg, agg)
        self.assertEqual(r.state, t3_checks.PASS, r.reason)
        # the diff/tolerance table is the deliverable; spot-check b_large
        self.assertTrue(any("tol +/-1.680" in d for d in r.details))

    def test_single_pool_exceeds_is_red_and_names_pool(self):
        # b_large has the tightest margin (+/-1.68): push P_B_BIG past it.
        reg = registry_loader.load(CASE_343_REG)
        agg = _within_tolerance_aggregate(reg, {"P_B_BIG": 1.80})
        r = t3_checks.check_area_chain(reg, agg)
        self.assertEqual(r.state, t3_checks.FAIL)
        self.assertIn("b_large", r.reason)
        # the friendly pool name, not the internal figure id
        self.assertNotIn("P_B_BIG", r.reason)

    def test_missing_tolerance_node_falls_back_to_single_dial_red(self):
        with open(CASE_343_REG, "r", encoding="utf-8") as f:
            raw = json.load(f)
        del raw["t3_2_tolerances"]
        with tempfile.NamedTemporaryFile("w", suffix=".json",
                                         delete=False) as tf:
            json.dump(raw, tf)
            path = tf.name
        try:
            reg = registry_loader.load(path)
            self.assertIsNone(reg.t3_2_tolerances)
            agg = _within_tolerance_aggregate(reg)  # ~128 m2 main gap
            r = t3_checks.check_area_chain(reg, agg)  # must not raise
            self.assertEqual(r.state, t3_checks.FAIL)
            self.assertIn("0.500 m2", r.reason)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
