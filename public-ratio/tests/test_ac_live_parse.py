#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for classification parsing helpers in ac_live (pure, no API)."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

from ac_live import (find_key, walk_classification_items,        # noqa: E402
                     label_from_element_classification)


class TestFindKey(unittest.TestCase):
    def test_nested_dict_and_list(self):
        obj = {"a": [{"b": {"target": 7}}]}
        self.assertEqual(find_key(obj, "target"), 7)

    def test_absent(self):
        self.assertIsNone(find_key({"a": 1}, "zzz"))


class TestWalkItems(unittest.TestCase):
    def test_wrapped_tree_with_children(self):
        tree = {"classificationItem": {
            "classificationItemId": {"guid": "g1"},
            "id": "CommonAll",
            "name": "ignored when id present",
            "children": [
                {"classificationItem": {
                    "classificationItemId": {"guid": "g2"},
                    "id": "",
                    "name": "NameOnly",
                    "children": []}},
            ]}}
        out = {}
        walk_classification_items(tree, out)
        self.assertEqual(out, {"g1": "CommonAll", "g2": "NameOnly"})

    def test_flat_shape(self):
        flat = {"classificationItemId": {"guid": "g3"}, "id": "X"}
        out = {}
        walk_classification_items(flat, out)
        self.assertEqual(out, {"g3": "X"})


class TestElementLabel(unittest.TestCase):
    G = {"g1": "CommonAll"}

    def test_assigned(self):
        d = {"classificationIds": [
            {"classificationId": {
                "classificationSystemId": {"guid": "s"},
                "classificationItemId": {"guid": "g1"}}}]}
        self.assertEqual(
            label_from_element_classification(d, self.G), "CommonAll")

    def test_nested_wrapper_shape(self):
        d = {"elementClassification": {"classificationIds": [
            {"classificationId": {
                "classificationItemId": {"guid": "g1"}}}]}}
        self.assertEqual(
            label_from_element_classification(d, self.G), "CommonAll")

    def test_unclassified(self):
        d = {"classificationIds": [
            {"classificationId": {
                "classificationSystemId": {"guid": "s"}}}]}
        self.assertIsNone(label_from_element_classification(d, self.G))

    def test_error_entry(self):
        d = {"error": {"code": 123, "message": "element not found"}}
        self.assertIsNone(label_from_element_classification(d, self.G))

    def test_unknown_guid_falls_back_to_guid(self):
        d = {"classificationIds": [
            {"classificationId": {
                "classificationItemId": {"guid": "gX"}}}]}
        self.assertEqual(
            label_from_element_classification(d, self.G), "gX")


class TestGDLParamHelpers(unittest.TestCase):
    def test_shape_a_parameters_list(self):
        from ac_live import gdl_param_value, iter_gdl_params
        e = {"parameters": [
            {"name": "gs_cont_pen", "type": "integer", "value": 95},
            {"name": "zone_own", "type": "string", "value": "CommonAll"},
        ]}
        self.assertEqual(gdl_param_value(e, "zone_own"), "CommonAll")
        self.assertIsNone(gdl_param_value(e, "missing"))
        self.assertEqual(dict(iter_gdl_params(e))["gs_cont_pen"], 95)

    def test_shape_b_flat_dict(self):
        from ac_live import gdl_param_value, iter_gdl_params
        e = {"zone_own": {"type": "string", "value": "CommonAll"},
             "pen": 95}
        self.assertEqual(gdl_param_value(e, "zone_own"), "CommonAll")
        self.assertEqual(gdl_param_value(e, "pen"), 95)
        self.assertEqual(dict(iter_gdl_params(e))["zone_own"],
                         "CommonAll")

    def test_garbage_entry(self):
        from ac_live import gdl_param_value
        self.assertIsNone(gdl_param_value(None, "x"))
        self.assertIsNone(gdl_param_value("oops", "x"))


class TestElementGuid(unittest.TestCase):
    class _W:
        def __init__(self, d):
            self._d = d

        def to_dict(self):
            return self._d

    def test_flat_guid(self):
        from ac_live import element_guid
        self.assertEqual(element_guid(self._W({"guid": "g1"})), "g1")

    def test_wrapped_guid(self):
        from ac_live import element_guid
        self.assertEqual(
            element_guid(self._W({"elementId": {"guid": "g2"}})), "g2")

    def test_deeply_nested_fallback(self):
        from ac_live import element_guid
        self.assertEqual(
            element_guid(self._W({"x": [{"y": {"guid": "g3"}}]})), "g3")

    def test_garbage(self):
        from ac_live import element_guid
        self.assertEqual(element_guid(self._W("oops")), "")
        self.assertEqual(element_guid(object()), "")


class TestStoryParsers(unittest.TestCase):
    def test_parse_stories_map_shapes(self):
        from ac_live import parse_stories_map
        flat = {"stories": [{"index": -15, "name": "STD 7-12F"},
                            {"index": 1, "name": "1F"}]}
        self.assertEqual(parse_stories_map(flat),
                         {-15: "STD 7-12F", 1: "1F"})
        wrapped = {"result": {"stories": [
            {"story": {"floorIndex": 2, "uName": "2F"}}]}}
        self.assertEqual(parse_stories_map(wrapped), {2: "2F"})
        self.assertEqual(parse_stories_map({"x": 1}), {})

    def test_element_floor_index_shapes(self):
        from ac_live import element_floor_index
        self.assertEqual(element_floor_index({"floorIndex": -15}), -15)
        self.assertEqual(element_floor_index(
            {"details": {"homeStoryIndex": 3}}), 3)
        self.assertIsNone(element_floor_index({"name": "x"}))
        self.assertIsNone(element_floor_index(None))

    # ---- SYA4 parse_story_heights (D-SYA1.10, verified ladder §2.2) --------
    @staticmethod
    def _case_343_stories_resp():
        """A GetStories-shaped resp reproducing the live case_343 ladder: FS anchor
        at idx -5, one hotlink-mother story BELOW FS (must be excluded), the
        real-floor set -4..15 with the §2.2 floor-to-floor heights, RF (15)
        topmost. Levels are cumulative sums of the target heights."""
        heights = {-4: 3.2, -3: 3.2, -2: 3.2, -1: 4.0, 0: 4.0,
                   1: 3.2, 2: 3.2, 3: 3.2, 4: 3.2, 5: 3.2, 6: 3.2,
                   7: 3.2, 8: 3.2, 9: 3.2, 10: 3.2, 11: 3.2,
                   12: 3.0, 13: 3.0, 14: 3.0}          # 15 (RF): undefined
        stories = [{"index": -6, "name": "mother", "level": -10.0},  # < FS
                   {"index": -5, "name": "FS", "level": -2.5}]       # anchor
        lvl = 0.0
        for i in range(-4, 16):
            stories.append({"index": i, "name": "S%d" % i, "level": lvl})
            lvl += heights.get(i, 0.0)
        return {"stories": stories}, heights

    def test_parse_story_heights_verified_ladder(self):
        from ac_live import parse_story_heights
        resp, heights = self._case_343_stories_resp()
        out = parse_story_heights(resp)
        # keys = the FS-boundary set with a defined height: -4..14 (RF absent)
        self.assertEqual(sorted(out), list(range(-4, 15)))
        # every §2.2 height reproduced exactly
        self.assertEqual(out, heights)
        # 2F..12F (idx 1..11) ALL standard 3.2
        for i in range(1, 12):
            self.assertEqual(out[i], 3.2)
        self.assertEqual(out[-1], 4.0)   # B1F -> ground (tall)
        self.assertEqual(out[0], 4.0)    # 1F (tall)
        self.assertEqual(out[12], 3.0)   # R1F 屋突
        self.assertEqual(out[14], 3.0)   # R3F (has height, benign no-massing)
        # topmost RF (15) undefined; FS(-5) and below-FS mother(-6) excluded
        self.assertNotIn(15, out)
        self.assertNotIn(-5, out)
        self.assertNotIn(-6, out)

    def test_parse_story_heights_anchor_absent_or_garbage(self):
        from ac_live import parse_story_heights
        # no FS anchor -> {} (read failure, NOT a wrong 0 height)
        self.assertEqual(parse_story_heights(
            {"stories": [{"index": 1, "name": "1F", "level": 0.0}]}), {})
        self.assertEqual(parse_story_heights({"x": 1}), {})
        # a custom anchor name is honored
        r = parse_story_heights(
            {"stories": [{"index": 0, "name": "GG", "level": 0.0},
                         {"index": 1, "name": "a", "level": 3.0},
                         {"index": 2, "name": "b", "level": 6.5}]},
            anchor_name="GG")
        self.assertEqual(r, {1: 3.5})   # idx 2 topmost -> undefined


if __name__ == "__main__":
    unittest.main(verbosity=2)
