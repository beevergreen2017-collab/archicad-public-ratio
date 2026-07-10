#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only diagnostic: list EXCLUSIVE zones whose TAI_Household (unit) is
empty/missing - the L2 household-mapping hold monitor.

Common-area zones (class contains the common-area marker) legitimately carry
no household id, so they are excluded: an empty unit there is NOT a hold. Only
an exclusive (專有) zone missing its unit id is a real L2 hold to chase. On the
2026-06-14 live read the exclusive-side unfilled count was 0 (the 337 empty
units were all common-area), which is why the rule layer ships holds: [].

Pure read: it connects a reader, reads zones via the case live_binding, and
prints the exclusive zones with no unit id. It changes NOTHING.

Usage (Windows, Archicad open, MCP server closed - one connection at a time):
    python -X utf8 scripts/find_unfilled_household_zones.py --registry <path>
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_PR_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(_PR_ROOT, "src"))
sys.path.insert(0, os.path.join(os.path.dirname(_PR_ROOT), "_platform", "src"))
_FIXTURES = os.path.join(_PR_ROOT, "fixtures", "live_panel")

import case_registry_loader as registry_loader  # noqa: E402
import registry_paths  # noqa: E402
from ac_live import ACLive  # noqa: E402
from read_live import read_live  # noqa: E402

# Built from codepoints so this source stays byte-ASCII (scripts/ convention).
_COMMON_MARKER = chr(0x5171) + chr(0x7528) + chr(0x90e8) + chr(0x5206)  # 共用部分
_EXCLUSIVE = chr(0x5c08) + chr(0x6709)  # 專有


def _empty(v):
    return v is None or (isinstance(v, str) and not v.strip())


def _is_common(zone):
    """A common-area zone (class value carries the common-area marker);
    such zones legitimately have no household id."""
    cv = zone.get("class_value")
    return cv is not None and _COMMON_MARKER in str(cv)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry",
                    default=os.path.join(_FIXTURES, "case_343.json"))
    args = ap.parse_args(argv)

    reg = registry_loader.load(
        registry_paths.resolve_registry(args.registry).registry_file)
    lb = reg.live_binding
    if lb is None or not lb.unit_gdl_param:
        print("[ERROR] live_binding.unit_gdl_param missing; nothing to check")
        return 1

    ac = ACLive()
    if not ac.connect():
        print("[ERROR] Archicad not reachable on 19723 (close the MCP server)")
        return 2

    # reuse the platform live-read seam; no story fetch needed for this check
    raw, _smap, _st = read_live(ac, lb, False)

    empty_unit = [z for z in raw if _empty(z.get("unit"))]
    # 專有-only: a common-area empty unit is expected, not a hold.
    exclusive_unfilled = [z for z in empty_unit if not _is_common(z)]
    common_skipped = len(empty_unit) - len(exclusive_unfilled)
    print("[INFO] %d zones read; %s unfilled = %d "
          "(skipped %d common-area empty-unit zones)"
          % (len(raw), _EXCLUSIVE, len(exclusive_unfilled), common_skipped))
    total_area = 0.0
    for z in exclusive_unfilled:
        area = z.get("area") or 0.0
        total_area += area
        print("  guid=%s  area=%.2f m2  story=%s  class=%s"
              % (z.get("guid"), area, z.get("story"), z.get("class_value")))
    print("[INFO] %s unfilled total area = %.2f m2" % (_EXCLUSIVE, total_area))
    return 0


if __name__ == "__main__":
    sys.exit(main())
