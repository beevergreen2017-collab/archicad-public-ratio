#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reverse-lookup a property by VALUE on one sample zone.

Use case: a schedule column header (e.g. balcony area) is a renamed
alias; the underlying property name is unknown. Pick a zone whose main
area is known from the schedule, then scan ALL properties on that zone
and report which property holds the expected balcony value.

Usage (Archicad open, MCP server closed):
    python -X utf8 find_balcony_property.py
    python -X utf8 find_balcony_property.py --zone-area 28.62 --target 3.03

Defaults match the schedule row observed on 2026-06-06 (unit A10, main
28.62 m2, balcony 3.03 m2). If the exact target is not found, every
numeric property in a plausible balcony range is listed so the right
name can be recognized by eye. No hit at all means the value lives in a
zone stamp GDL parameter (Tapir route).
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
from ac_live import ACLive, extract_value        # noqa: E402

DEF_BATCH = 80
ZONE_BATCH = 50


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry",
                    default=os.path.join(_FIXTURES, "case_343.json"))
    ap.add_argument("--zone-area", type=float, default=28.62,
                    help="main area of the sample zone (from schedule)")
    ap.add_argument("--target", type=float, default=3.03,
                    help="expected balcony value on that zone")
    ap.add_argument("--tol", type=float, default=0.005)
    ap.add_argument("--low", type=float, default=0.2,
                    help="plausible-range lower bound")
    ap.add_argument("--high", type=float, default=12.0,
                    help="plausible-range upper bound")
    args = ap.parse_args(argv)

    reg = registry_loader.load(
        registry_paths.resolve_registry(args.registry).registry_file)
    if reg.live_binding is None or not reg.live_binding.area_property:
        print("[ERROR] live_binding.area_property missing in registry")
        return 1
    area_name = reg.live_binding.area_property

    ac = ACLive()
    if not ac.connect():
        print("[ERROR] Archicad not reachable on port 19723 "
              "(close the MCP server first)")
        return 2
    area_pid = ac.resolve_property(area_name)
    if area_pid is None:
        print("[ERROR] area property not found: %s" % area_name)
        return 1

    # ---- pass 1: find one zone whose main area matches
    zones_raw = ac.acc.GetElementsByType("Zone")
    elem_ids = [z.elementId for z in zones_raw]
    sample = None
    found_area = None
    for start in range(0, len(elem_ids), ZONE_BATCH):
        batch = elem_ids[start:start + ZONE_BATCH]
        vals = ac.acc.GetPropertyValuesOfElements(batch, [area_pid])
        for zi, vw in enumerate(vals):
            pv = vw.to_dict().get("propertyValues", [])
            v = extract_value(pv[0]) if pv else None
            try:
                fv = float(v)
            except (TypeError, ValueError):
                continue
            if abs(fv - args.zone_area) <= args.tol:
                sample = batch[zi]
                found_area = fv
                break
        if sample is not None:
            break
    if sample is None:
        print("[ERROR] no zone with main area %.3f (+/- %.3f) found - "
              "pick another row from the schedule and pass --zone-area"
              % (args.zone_area, args.tol))
        return 1
    print("[OK] sample zone located (main area %.3f)" % found_area)

    # ---- pass 2: scan ALL properties on that single zone
    all_pids = ac.acc.GetAllPropertyIds()
    exact = []
    plausible = []
    for start in range(0, len(all_pids), DEF_BATCH):
        chunk = all_pids[start:start + DEF_BATCH]
        defs = ac.acc.GetDetailsOfProperties(chunk)
        vals = ac.acc.GetPropertyValuesOfElements([sample], chunk)
        pvals = vals[0].to_dict().get("propertyValues", [])
        for i, pv in enumerate(pvals):
            v = extract_value(pv)
            if isinstance(v, bool) or v is None:
                continue
            try:
                fv = float(v)
            except (TypeError, ValueError):
                continue
            dd = defs[i].to_dict().get("propertyDefinition", {})
            name = "%s/%s" % (dd.get("group", {}).get("name", ""),
                              dd.get("name", ""))
            if abs(fv - args.target) <= args.tol:
                exact.append((name, fv))
            elif args.low < fv < args.high:
                plausible.append((name, fv))
        print("  scan %d/%d" % (min(start + DEF_BATCH, len(all_pids)),
                                len(all_pids)))

    print("")
    if exact:
        print("[HIT] properties holding %.3f on the sample zone:"
              % args.target)
        for name, fv in exact:
            print("    %-40s = %.4f" % (name, fv))
        print("")
        print("[PASTE] most likely registry line:")
        print('    "balcony_area_property": "%s",' % exact[0][0])
    else:
        print("[MISS] no property holds %.3f on the sample zone."
              % args.target)
        if plausible:
            print("Numeric properties in %.1f..%.1f (recognize by eye):"
                  % (args.low, args.high))
            for name, fv in plausible:
                print("    %-40s = %.4f" % (name, fv))
        else:
            print("No plausible numeric properties either - the balcony "
                  "value lives in a zone stamp GDL parameter; install "
                  "Tapir and report back (gdl: carrier for balcony will "
                  "be wired).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
