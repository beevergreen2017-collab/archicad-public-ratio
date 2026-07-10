#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One-shot diagnostic for the story_filter switch (ADR-004 phase 2).

Reads zones from the live model ONCE, then aggregates under three
story-scope configs and prints the per-pool / ratio diff, so the
blacklist -> FS-anchor switch is accepted only when the blacklist and
anchor aggregates are byte-identical (else the diff is handed to Kuma for
per-zone adjudication; the numbers are never auto-adjusted).

  blacklist only      = current behavior (live_binding.story_exclude)
  anchor only         = target end state (story_filter)
  anchor + blacklist  = phase-2 intersection (both present)

Usage (Archicad open with the case model, MCP server closed, port 19723):
    python -X utf8 scripts/compare_story_filters.py
    python -X utf8 scripts/compare_story_filters.py --anchor FS
    python -X utf8 scripts/compare_story_filters.py --registry <path>

Leave this script in scripts/ as a reusable diagnostic.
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
import compute  # noqa: E402
import registry_paths  # noqa: E402
from ac_live import ACLive  # noqa: E402


def _agg_under(zones, stories_map, story_filter, blacklist, cat_map, pool_map):
    kept, stats, err = compute.apply_story_filters(
        zones, stories_map, story_filter, blacklist, cat_map)
    if err:
        return None, stats, err
    return compute.aggregate_zones(kept, pool_map), stats, None


def _dump(label, agg, stats, err):
    if err:
        print("  [%s] FILTER ERROR: %s" % (label, err))
        return
    print("  [%s] exclusive_main=%.3f balcony=%.3f total=%.3f"
          % (label, agg.exclusive_main, agg.exclusive_balcony,
             agg.exclusive_total))
    for k in sorted(agg.pool_raw):
        print("        pool %s = %.3f" % (k, agg.pool_raw[k]))
    print("        dropped: anchor %d / %.2f m2   blacklist %d / %.2f m2"
          % (stats["anchor_zones"], stats["anchor_area"],
             stats["story_zones"], stats["story_area"]))
    print("        unclassified zones: %d" % agg.unclassified_count)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry",
                    default=os.path.join(_FIXTURES, "case_343.json"))
    ap.add_argument("--anchor", default="FS")
    args = ap.parse_args(argv)

    reg = registry_loader.load(
        registry_paths.resolve_registry(args.registry).registry_file)
    lb = reg.live_binding
    if lb is None or not lb.area_property or not lb.classify_property:
        print("[ERROR] registry live_binding incomplete; fill it first")
        return 1

    ac = ACLive()
    if not ac.connect():
        print("[ERROR] Archicad not reachable on port 19723 "
              "(close the Claude Desktop MCP server first - one "
              "connection at a time)")
        return 2

    zones = ac.read_zones(
        lb.area_property, lb.classify_property,
        balcony_property=lb.balcony_area_property,
        story_property=lb.story_property,
        category_property=lb.category_property,
        unit_gdl_param=lb.unit_gdl_param,
        progress=lambda m: print("  " + m))
    stories_map = ac.get_stories_map()
    print("[INFO] %d zones read; %d stories; anchor=%s"
          % (len(zones), len(stories_map), args.anchor))
    if compute.resolve_anchor_index(stories_map, args.anchor) is None:
        print("[WARN] anchor '%s' not found in the stories table: %s"
              % (args.anchor, sorted(stories_map.items())))

    sf = registry_loader.StoryFilter(
        "min_story_anchor", args.anchor,
        {"source": "office_convention", "doc": "compare", "date": "runtime"})

    a_bl, s_bl, e_bl = _agg_under(zones, stories_map, None,
                                  lb.story_exclude, lb.category_map,
                                  lb.pool_map)
    a_an, s_an, e_an = _agg_under(zones, stories_map, sf, [],
                                  lb.category_map, lb.pool_map)
    a_ix, s_ix, e_ix = _agg_under(zones, stories_map, sf,
                                  lb.story_exclude, lb.category_map,
                                  lb.pool_map)

    print("=== blacklist only (current) ===")
    _dump("blacklist", a_bl, s_bl, e_bl)
    print("=== anchor only (target) ===")
    _dump("anchor", a_an, s_an, e_an)
    print("=== anchor + blacklist (phase-2 intersection) ===")
    _dump("intersection", a_ix, s_ix, e_ix)

    if a_bl is not None and a_an is not None:
        r_bl = compute.compute_ratio(reg, a_bl).public_ratio
        r_an = compute.compute_ratio(reg, a_an).public_ratio
        print("=== ratios ===")
        print("  blacklist public_ratio: %s"
              % ("%.6f" % r_bl if r_bl is not None else "n/a"))
        print("  anchor    public_ratio: %s"
              % ("%.6f" % r_an if r_an is not None else "n/a"))
        same = (a_bl.exclusive_main == a_an.exclusive_main
                and a_bl.exclusive_balcony == a_an.exclusive_balcony
                and a_bl.pool_raw == a_an.pool_raw)
        if same:
            print("=== VERDICT: BYTE-IDENTICAL - safe to remove blacklist ===")
        else:
            print("=== VERDICT: DIFF - hand to Kuma, do NOT auto-adjust ===")
            print("  exclusive_main diff: %+.3f"
                  % (a_an.exclusive_main - a_bl.exclusive_main))
            print("  exclusive_balcony diff: %+.3f"
                  % (a_an.exclusive_balcony - a_bl.exclusive_balcony))
            for k in sorted(set(a_bl.pool_raw) | set(a_an.pool_raw)):
                print("  pool %s diff: %+.3f"
                      % (k, a_an.pool_raw.get(k, 0.0)
                         - a_bl.pool_raw.get(k, 0.0)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
