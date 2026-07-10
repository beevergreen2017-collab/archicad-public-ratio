#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export the live BIM exclusive (專有) (story, TAI_Household) pairs - the
--bim-keys input for validate_household_mapping.py (L2-4) Stage 3.

Read-only, single connection, same seam as the L2-2 monitor (ac_live +
read_live). Filters exclusive zones (class carries the 專有部分 marker),
collects (story, unit) pairs, and writes a JSON array to --out.

COMPOSITE KEY: the deed/BIM unit code is bare and reused across floors (one
code can span up to ~11 floors), so the unit alone is NOT unique - the join
key is (story, unit). We therefore emit (story, unit) pairs and dedup ONLY on
the full pair (interior + balcony zones of the same household collapse); the
floor is never dropped, so B1@2F and B1@3F stay distinct.

PII: the --out file is the full (story, household-code) set (the BIM side of
the deed roster) - PII, NOT committed; keep it on-machine and feed it to
validate via --bim-keys. The console prints COUNTS ONLY (distinct unit + pair
counts), never a code. An exclusive zone with an empty unit is skipped and
only counted (B5 showed 0).

Usage (Windows, Archicad open, MCP server closed - one connection at a time):
    python -X utf8 scripts/dump_exclusive_keys.py --registry <path> --out <pairs.json>
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_PR_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(_PR_ROOT, "src"))
sys.path.insert(0, os.path.join(os.path.dirname(_PR_ROOT), "_platform", "src"))
_FIXTURES = os.path.join(_PR_ROOT, "fixtures", "live_panel")

import case_registry_loader as registry_loader  # noqa: E402
import compute  # noqa: E402
import registry_paths  # noqa: E402
from ac_live import ACLive  # noqa: E402
from read_live import read_live  # noqa: E402

# Built from codepoints so this source stays byte-ASCII (scripts/ convention);
# matches the registry class values (case_343.json 專有部分).
_EXCLUSIVE_MARKER = chr(0x5c08) + chr(0x6709) + chr(0x90e8) + chr(0x5206)


def _empty(v):
    return v is None or (isinstance(v, str) and not v.strip())


def _is_exclusive(zone):
    cv = zone.get("class_value")
    return cv is not None and _EXCLUSIVE_MARKER in str(cv)


def collect_exclusive_pairs(zones):
    """Pure: from live zones, return (pairs, distinct_units, skipped_empty).

    pairs = sorted list of {"story", "unit"}, deduped ONLY on the full
    (story, unit) pair (so a unit reused across floors yields one pair per
    floor; interior + balcony zones of one household collapse). The unit is
    kept verbatim (only whitespace-trimmed - the household suffix is kept).
    distinct_units is the count of distinct unit codes (bare; < pairs when a
    code spans multiple floors). Empty unit ids are skipped and counted."""
    seen = set()
    pairs = []
    units = set()
    skipped_empty = 0
    for zone in zones:
        if not _is_exclusive(zone):
            continue
        unit = zone.get("unit")
        if _empty(unit):
            skipped_empty += 1
            continue
        unit = unit.strip() if isinstance(unit, str) else str(unit)
        story = zone.get("story")
        story = story.strip() if isinstance(story, str) else str(story)
        units.add(unit)
        key = (story, unit)
        if key not in seen:
            seen.add(key)
            pairs.append({"story": story, "unit": unit})
    pairs.sort(key=lambda p: (p["story"], p["unit"]))
    return pairs, len(units), skipped_empty


def canonical_exclusive_pairs(raw, stories_map, story_filter,
                              story_exclude, category_map):
    """Reuse compute.apply_story_filters (the pipeline's own kept filter - NO
    new blacklist) to drop the same template / out-of-scope zones compute
    drops, THEN collect exclusive pairs from the kept set. This is why dump
    matches compute's canonical count (e.g. raw 374 -> kept 343): the 標準層
    template zones sit at a story_index below the FS anchor and are filtered
    out by filter_below_anchor.

    Returns (pairs, distinct_units, skipped_empty, kept_total, fstats, error).
    On a story-filter error (e.g. anchor not found) returns
    ([], 0, 0, 0, fstats, error) so the caller can fail loud and never emit a
    half-filtered set."""
    kept, fstats, error = compute.apply_story_filters(
        raw, stories_map, story_filter, story_exclude, category_map)
    if error:
        return [], 0, 0, 0, fstats, error
    pairs, distinct_units, skipped_empty = collect_exclusive_pairs(kept)
    return pairs, distinct_units, skipped_empty, len(kept), fstats, None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry",
                    default=os.path.join(_FIXTURES, "case_343.json"))
    ap.add_argument("--out", required=True,
                    help="output JSON path for the (story, unit) pairs "
                         "(PII; do NOT commit)")
    args = ap.parse_args(argv)

    reg = registry_loader.load(
        registry_paths.resolve_registry(args.registry).registry_file)
    lb = reg.live_binding
    if lb is None or not lb.unit_gdl_param:
        print("[ERROR] live_binding.unit_gdl_param missing; nothing to export")
        return 1

    ac = ACLive()
    if not ac.connect():
        print("[ERROR] Archicad not reachable on 19723 (close the MCP server)")
        return 2

    # need the stories table to apply the compute story filter (anchor)
    raw, stories_map, st = read_live(ac, lb, reg.story_filter is not None)
    if st["stories_unreadable"]:
        print("[ERROR] stories table unreadable (GetStories/Tapir); cannot "
              "apply the compute story filter - refresh / check the Add-On")
        return 3

    (pairs, distinct_units, skipped, kept_total, fstats,
     error) = canonical_exclusive_pairs(
        raw, stories_map, reg.story_filter, lb.story_exclude, lb.category_map)
    if error:
        print("[ERROR] story filter: %s (not emitting a half-filtered set)"
              % error)
        return 4

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(pairs, f, ensure_ascii=False, indent=0)

    print("[INFO] raw=%d kept=%d (below_anchor=%d, blacklist=%d, category=%d); "
          "distinct unit=%d pairs=%d"
          % (len(raw), kept_total, fstats.get("anchor_zones", 0),
             fstats.get("story_zones", 0), fstats.get("category_zones", 0),
             distinct_units, len(pairs)))
    if skipped:
        print("[WARN] %d exclusive zone(s) had empty unit (skipped; "
              "codes not shown)" % skipped)
    print("[INFO] wrote %s (PII: (story,unit) household set; do NOT commit)"
          % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
