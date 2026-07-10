#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the platform atomic sidecar publish (P1b).

Mechanism only: path layout, pure-ASCII bytes (non-ASCII as \\u escapes),
JSON round-trip, trailing newline, and overwrite.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]   # _platform
sys.path.insert(0, str(ROOT / "src"))

from sidecar import publish_sidecar  # noqa: E402

# non-ASCII probe value built from codepoints so this source stays byte-ASCII
NON_ASCII = chr(0x4e2d) + chr(0x6587)   # two CJK chars


class SidecarTests(unittest.TestCase):
    def test_writes_pure_ascii_and_roundtrips(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"schema_version": "pr-result-1", "v": NON_ASCII, "n": 1}
            path = publish_sidecar(d, "case1", env)
            self.assertEqual(
                path, os.path.join(d, "published", "case1.result.json"))
            with open(path, "rb") as f:
                raw = f.read()
            self.assertTrue(all(b < 128 for b in raw))   # ensure_ascii bytes
            self.assertTrue(raw.endswith(b"\n"))
            with open(path, "r", encoding="ascii") as f:
                self.assertEqual(json.load(f), env)       # escapes round-trip

    def test_overwrite_replaces(self):
        with tempfile.TemporaryDirectory() as d:
            publish_sidecar(d, "c", {"a": 1})
            path = publish_sidecar(d, "c", {"a": 2})
            with open(path, "r", encoding="ascii") as f:
                self.assertEqual(json.load(f)["a"], 2)


if __name__ == "__main__":
    unittest.main()
