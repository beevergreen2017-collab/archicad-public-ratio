#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Locate which classification system contains given item labels.

Usage (Archicad open, MCP server closed):
    python -X utf8 find_class_system.py            (default search terms)
    python -X utf8 find_class_system.py <term> ...

Prints every classification system with its item count, the items whose
label matches any search term, and - when exactly one system hits - the
ready-to-paste registry line.
"""

import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

from ac_live import ACLive, walk_classification_items  # noqa: E402

# default terms: "\u5340\u5206\u6240\u6709" = the branch name,
# "\u793e\u5340\u5927\u516c" / "\u5c08\u6709\u90e8\u5206" = known values
DEFAULT_TERMS = ["\u5340\u5206\u6240\u6709",
                 "\u793e\u5340\u5927\u516c",
                 "\u5c08\u6709\u90e8\u5206"]


def main(argv=None):
    terms = (argv if argv else sys.argv[1:]) or DEFAULT_TERMS
    ac = ACLive()
    if not ac.connect():
        print("[ERROR] Archicad not reachable on port 19723 "
              "(close the MCP server first)")
        return 2
    systems = ac.list_classification_systems()
    if not systems:
        print("[ERROR] no classification systems in project")
        return 1
    winners = []
    for name, guid in systems:
        sys_id = ac.act.ClassificationSystemId(guid)
        labels = {}
        for it in ac.acc.GetAllClassificationsInSystem(sys_id):
            walk_classification_items(it.to_dict(), labels)
        hits = sorted(v for v in set(labels.values())
                      if any(t in v for t in terms))
        print("[SYS] %s  (items: %d, hits: %d)"
              % (name, len(labels), len(hits)))
        for h in hits[:30]:
            print("    " + h)
        if hits:
            winners.append(name)
    print("")
    if len(winners) == 1:
        print("[PASTE] registry live_binding line:")
        print('    "classify_property": "classification:%s",' % winners[0])
    elif not winners:
        print("[WARN] no system contains the search terms - the value "
              "may live in a zone stamp GDL parameter instead; report "
              "back and we will switch carrier (Tapir route)")
    else:
        print("[WARN] multiple systems hit: %s - pick the one whose "
              "item labels match the dropdown" % ", ".join(winners))
    return 0


if __name__ == "__main__":
    sys.exit(main())
