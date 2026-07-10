#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dump zone stamp GDL parameters to find the internal name of a
localized parameter (e.g. the one shown as a Chinese description in the
zone settings dialog).

Requires the Tapir Add-On installed in Archicad.

Usage (Archicad open, MCP server closed):
    python -X utf8 list_gdl_params.py                 (first 3 zones)
    python -X utf8 list_gdl_params.py --count 5
    python -X utf8 list_gdl_params.py --all           (include ASCII values)
    python -X utf8 list_gdl_params.py --zone-area 28.62
        (sample zones whose MAIN AREA matches - guarantees the right
         zone stamp when different stamps coexist in the model)
    python -X utf8 list_gdl_params.py --raw           (dump the raw
         first response entry, for response-shape debugging)
Run WITHOUT piping into Select-String first - pipes hide error lines.

Parameters whose values contain non-ASCII text are printed first -
the classification parameter you are hunting stores values like
"<ownership>: <pool>" in Chinese, so it will be in that group. Use the
printed NAME with the 'gdl:' prefix in the registry, e.g.
    "classify_property": "gdl:<name>",
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_PR_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(_PR_ROOT, "src"))
sys.path.insert(0, os.path.join(os.path.dirname(_PR_ROOT), "_platform", "src"))
_FIXTURES = os.path.join(_PR_ROOT, "fixtures", "live_panel")

import case_registry_loader as registry_loader           # noqa: E402
import registry_paths  # noqa: E402
from ac_live import (ACLive, iter_gdl_params, extract_value,  # noqa: E402
                     element_guid)


def has_cjk(v):
    return isinstance(v, str) and any(ord(ch) > 127 for ch in v)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--all", action="store_true",
                    help="also print parameters with ASCII-only values")
    ap.add_argument("--zone-area", type=float, default=None,
                    help="sample zones whose main area matches this "
                         "value (uses live_binding.area_property)")
    ap.add_argument("--tol", type=float, default=0.005)
    ap.add_argument("--registry",
                    default=os.path.join(_FIXTURES, "case_343.json"))
    ap.add_argument("--raw", action="store_true",
                    help="dump raw first response entry (shape debug)")
    ap.add_argument("--exclusive", action="store_true",
                    help="sample zones whose classification value maps "
                         "to EXCLUSIVE_MAIN in the registry pool_map "
                         "(no Chinese needed on the command line)")
    args = ap.parse_args(argv)

    ac = ACLive()
    if not ac.connect():
        print("[ERROR] Archicad not reachable on port 19723 "
              "(close the MCP server first)")
        return 2

    zones_raw = ac.acc.GetElementsByType("Zone")
    if not zones_raw:
        print("[ERROR] no zones in project")
        return 1
    elem_ids = [z.elementId for z in zones_raw]

    def guid_of(e):
        return element_guid(e)

    if args.exclusive:
        reg = registry_loader.load(
            registry_paths.resolve_registry(args.registry).registry_file)
        lb = reg.live_binding
        targets = [k for k, v in lb.pool_map.items()
                   if v == "EXCLUSIVE_MAIN"]
        if not targets:
            print("[ERROR] no pool_map entry maps to EXCLUSIVE_MAIN")
            return 1
        cls_pid = ac.resolve_property(lb.classify_property)
        if cls_pid is None:
            print("[ERROR] classify property not found: %s"
                  % lb.classify_property)
            return 1
        guids = []
        for start in range(0, len(elem_ids), 50):
            batch = elem_ids[start:start + 50]
            vals = ac.acc.GetPropertyValuesOfElements(batch, [cls_pid])
            for zi, vw in enumerate(vals):
                pv = vw.to_dict().get("propertyValues", [])
                v = extract_value(pv[0]) if pv else None
                if v is not None and str(v) in targets:
                    g = guid_of(batch[zi])
                    if g:
                        guids.append(g)
                if len(guids) >= args.count:
                    break
            if len(guids) >= args.count:
                break
        if not guids:
            print("[ERROR] no zone classified as EXCLUSIVE_MAIN found")
            return 1
        print("[INFO] sampling %d EXCLUSIVE_MAIN zones" % len(guids))
    elif args.zone_area is not None:
        reg = registry_loader.load(
            registry_paths.resolve_registry(args.registry).registry_file)
        area_pid = ac.resolve_property(reg.live_binding.area_property)
        if area_pid is None:
            print("[ERROR] area property not found: %s"
                  % reg.live_binding.area_property)
            return 1
        guids = []
        for start in range(0, len(elem_ids), 50):
            batch = elem_ids[start:start + 50]
            vals = ac.acc.GetPropertyValuesOfElements(batch, [area_pid])
            for zi, vw in enumerate(vals):
                pv = vw.to_dict().get("propertyValues", [])
                v = extract_value(pv[0]) if pv else None
                try:
                    fv = float(v)
                except (TypeError, ValueError):
                    continue
                if abs(fv - args.zone_area) <= args.tol:
                    g = guid_of(batch[zi])
                    if g:
                        guids.append(g)
                if len(guids) >= args.count:
                    break
            if len(guids) >= args.count:
                break
        if not guids:
            print("[ERROR] no zone with main area %.3f found"
                  % args.zone_area)
            return 1
        print("[INFO] sampling %d zones with main area %.3f"
              % (len(guids), args.zone_area))
    else:
        guids = [g for g in (guid_of(e) for e in elem_ids[:args.count])
                 if g]
        print("[INFO] sampling first %d zones" % len(guids))
    entries = ac.get_gdl_parameters(guids)
    if args.raw:
        print("[RAW] first response entry (truncated to 3000 chars):")
        print(repr(entries[0])[:3000] if entries else "<empty list>")
        print("")
    if not entries:
        print("[ERROR] empty response - is the Tapir Add-On installed "
              "and Archicad restarted?")
        return 1

    for i, entry in enumerate(entries):
        pairs = list(iter_gdl_params(entry))
        cjk = [(n, v) for (n, v) in pairs if has_cjk(v)]
        print("")
        print("[ZONE %d] %s  (params: %d, non-ascii values: %d)"
              % (i + 1, guids[i] if i < len(guids) else "?",
                 len(pairs), len(cjk)))
        print("  -- candidates (non-ascii values) --")
        for n, v in cjk:
            print("    %-28s = %s" % (n, v))
        if args.all:
            print("  -- all other parameters --")
            for n, v in pairs:
                if (n, v) not in cjk:
                    print("    %-28s = %r" % (n, v))
    print("")
    print("[NEXT] pick the parameter whose values match the dropdown, "
          "then set in the registry:")
    print('    "classify_property": "gdl:<that name>",')
    return 0


if __name__ == "__main__":
    sys.exit(main())
