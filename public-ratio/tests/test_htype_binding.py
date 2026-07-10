#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LiveBinding.htype_property parse + repo binding (U1 Commit 2 / Commit 5).

The unit-mix reader extension (ADR-U1-1 D-U1.4) adds an optional
live_binding.htype_property; Commit 5 binds it in the authoritative repo
fixture so the fan-out is tracked + reproducible (no live/repo drift). Tests:
the fixture binds the exact handle; absent -> None; an arbitrary value parses.
The handle is built from codepoints so this source stays byte-ASCII.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import case_registry_loader as registry_loader  # noqa: E402

FIX = ROOT / "fixtures" / "live_panel" / "case_343.json"

# the live unit-type property group/name handle (codepoints -> ASCII source)
HANDLE = (chr(0x5bb9) + chr(0x7a4d) + chr(0x6aa2) + chr(0x8a0e)
          + "<" + chr(0x8a2d) + chr(0x5b9a) + ">/"
          + chr(0x6236) + chr(0x578b) + chr(0x5206) + chr(0x985e)
          + chr(0x8272) + chr(0x5f69))


def _load_with(mutate):
    raw = json.loads(FIX.read_text(encoding="utf-8"))
    mutate(raw)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "r.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=True)
        return registry_loader.load(p)


class HtypeBinding(unittest.TestCase):
    def test_fixture_binds_the_htype_handle(self):
        reg = registry_loader.load(str(FIX))
        self.assertEqual(reg.live_binding.htype_property, HANDLE)

    def test_absent_htype_property_is_none(self):
        reg = _load_with(lambda r: r["live_binding"].pop("htype_property",
                                                         None))
        self.assertIsNone(reg.live_binding.htype_property)

    def test_arbitrary_htype_property_parsed(self):
        reg = _load_with(
            lambda r: r["live_binding"].__setitem__("htype_property",
                                                    "Group/HType"))
        self.assertEqual(reg.live_binding.htype_property, "Group/HType")


if __name__ == "__main__":
    unittest.main()
