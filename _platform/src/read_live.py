#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Platform live-read step (P1b read hoist).

The one place that turns an injected reader into raw zones + a stories map.
Reader-agnostic by construction: it calls ``read_zones(...)`` and
``get_stories_map()`` on whatever reader it is handed (ACLive in the live
panel, StaticReader in mock mode and tests) and NEVER imports the Archicad
connection layer (ac_live / ACLive). Mechanism only - it reads, it does not
filter, aggregate, or judge anchors.

Policy split (ADR-005 D4): a transient stories read failure is reported in
read_status; deciding whether an anchor *should* exist (anchor-not-found vs
keep-all) stays with the public-ratio compute step, which alone knows the
registry. An EMPTY stories table while stories were requested is a
GetStories/Tapir read failure, NOT proof the anchor is absent - so the two
are kept distinguishable here and downstream.

Stories are fetched only when ``want_stories`` is set (the caller passes
``registry.story_filter is not None``), preserving the prior behavior of
not touching GetStories when no story filter is configured.
"""


def read_live(reader, live_binding, want_stories, progress=None):
    """Run the live read. Returns ``(raw_zones, stories_map, read_status)``.

    reader        - injected reader exposing read_zones(...) +
                    get_stories_map(); the caller owns its connection.
    live_binding  - the case live_binding (property names to read).
    want_stories  - fetch the stories table (only when a story filter is
                    configured); when False stories_map stays empty and
                    get_stories_map() is never called.
    read_status   - {"stories_unreadable": bool}: True iff stories were
                    requested but the table came back empty (a transient
                    read failure, distinct from anchor-not-found).
    """
    lb = live_binding
    # htype_property: consumer-parameterized projection extension (ADR-U1-1,
    # Option 1). The 2nd consumer (unit-mix) sets live_binding.htype_property to
    # pull the unit-type (htype) dimension in the same single read; getattr
    # keeps it backward-compatible (None -> byte-identical for public-ratio).
    raw = reader.read_zones(
        lb.area_property, lb.classify_property,
        balcony_property=lb.balcony_area_property,
        story_property=lb.story_property,
        category_property=lb.category_property,
        unit_gdl_param=lb.unit_gdl_param,
        htype_property=getattr(lb, "htype_property", None),
        massing_binding=getattr(lb, "massing_binding", None),
        progress=progress)

    stories_map = {}
    stories_unreadable = False
    if want_stories:
        stories_map = reader.get_stories_map()
        if not stories_map:
            stories_unreadable = True

    return raw, stories_map, {"stories_unreadable": stories_unreadable}
