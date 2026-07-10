#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dump the raw Tapir GetDetailsOfElements entry of one zone, to see
what fields (floor index, zone category, ...) are available.

Usage (Archicad open, MCP server closed):
    python -X utf8 dump_zone_details.py
"""
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

from ac_live import ACLive, element_guid  # noqa: E402


def main():
    ac = ACLive()
    if not ac.connect():
        print("[ERROR] Archicad not reachable (close MCP first)")
        return 2
    zones = ac.acc.GetElementsByType("Zone")
    if not zones:
        print("[ERROR] no zones")
        return 1
    g = element_guid(zones[0])
    print("[INFO] zone guid:", g)
    cid = ac._addon_cmd("GetDetailsOfElements")
    resp = ac.acc.ExecuteAddOnCommand(
        cid, {"elements": [{"elementId": {"guid": g}}]})
    print("[RAW] GetDetailsOfElements (truncated 4000):")
    print(repr(resp)[:4000])
    try:
        sm = ac.get_stories_map()
        print("")
        print("[STORIES]", sorted(sm.items())[:30])
    except Exception as e:
        print("[STORIES] error:", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
