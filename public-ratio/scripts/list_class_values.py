#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""List distinct classification values on live zones, with exact strings.

Why: pool_map keys must match the API-returned value strings byte-for-
byte (full-width colons, parentheses included). Never transcribe from a
screenshot; let the model tell you.

Usage (Archicad open, MCP server closed):
    python -X utf8 list_class_values.py
    python -X utf8 list_class_values.py --registry case_registry\\case_343.json

Reads area_property / classify_property from the registry live_binding;
both can be overridden with --area-prop / --prop. Prints, per distinct
classification value: zone count and live area subtotal (a free preview
to eyeball against decode report section 5), then a ready-to-paste
pool_map skeleton with the exact strings.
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
import registry_paths  # noqa: E402


def summarize(zones):
    """zone rows -> {class_value_or_<none>: (count, area_sum)}"""
    stats = {}
    for z in zones:
        cv = z.get("class_value")
        cv = cv if cv is not None else "<none>"
        a = z.get("area") or 0.0
        c, s = stats.get(cv, (0, 0.0))
        stats[cv] = (c + 1, s + a)
    return stats


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry",
                    default=os.path.join(_FIXTURES, "case_343.json"))
    ap.add_argument("--prop", default=None,
                    help="classification property (Group/Name), "
                         "overrides registry live_binding")
    ap.add_argument("--area-prop", default=None,
                    help="area property (Group/Name), overrides registry")
    args = ap.parse_args(argv)

    reg = registry_loader.load(
        registry_paths.resolve_registry(args.registry).registry_file)
    lb = reg.live_binding
    cls_prop = args.prop or (lb.classify_property if lb else None)
    area_prop = args.area_prop or (lb.area_property if lb else None)
    if not cls_prop or not area_prop:
        print("[ERROR] fill live_binding.area_property and "
              ".classify_property in the registry, or pass "
              "--area-prop / --prop")
        return 1

    from ac_live import ACLive
    ac = ACLive()
    if not ac.connect():
        print("[ERROR] Archicad not reachable on port 19723 "
              "(is it open? close the Claude Desktop MCP server first - "
              "one connection at a time)")
        return 2

    print("[INFO] area property    : %s" % area_prop)
    print("[INFO] classify property: %s" % cls_prop)
    zones = ac.read_zones(area_prop, cls_prop,
                          progress=lambda m: print("  " + m))
    stats = summarize(zones)
    print("[OK] %d zones, %d distinct classification values"
          % (len(zones), len(stats)))
    print("%8s  %14s   %s" % ("zones", "area m2", "value (exact string)"))
    for cv in sorted(stats):
        c, s = stats[cv]
        print("%8d  %14.3f   %s" % (c, s, cv))

    skeleton = {cv: "TBD" for cv in sorted(stats) if cv != "<none>"}
    print("")
    print("[PASTE] pool_map skeleton - replace each TBD with "
          "EXCLUSIVE_MAIN / EXCLUSIVE_BALCONY / EXCLUDED / a pool key:")
    print(json.dumps(skeleton, ensure_ascii=True, indent=2))
    if "<none>" in stats:
        c, s = stats["<none>"]
        print("[WARN] %d zones (%.3f m2) have NO classification value - "
              "they will stay unclassified until fixed in the model or "
              "intentionally excluded" % (c, s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
