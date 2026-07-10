"""Resolve a deed household code (+ its floor) to the BIM TAI_Household key,
using the L2 mapping rules (ADR L2-1).

PURE function: it reads NOTHING live and consults NO deed roster - it applies
the structural rule layer only. The BIM-side existence check (is this key
actually present in the model?) is a Stage-3 validation concern, not this
resolver's job.

resolution_order is explicit > pattern > hold. A matched rule yields
``NFKC(stem) + suffix``; the explicit erratum rewrites the stem (B{n} ->
SB{n}) only when floor-gated. HOLD is returned when no rule produces a key
(empty/unmappable code, or a declared hold).
"""

import re
import unicodedata

# Sentinel for "no mapping" - deliberately not a producible BIM key.
HOLD = "__HOLD__"


def _norm(value) -> str:
    return unicodedata.normalize("NFKC", str(value)).strip()


def _apply_transform(rule, deed, match):
    """Produce the BIM key for a matched rule, dispatched explicitly on
    rule.transform (the loader has already validated the payload)."""
    if rule.transform == "append_suffix":
        return deed + rule.suffix
    if rule.transform == "to_canonical_then_append":
        n = match.group(1) if (match is not None and match.groups()) else ""
        stem = rule.to_canonical.replace("{n}", n)
        return _norm(stem) + rule.suffix
    raise ValueError("unknown transform: %r" % rule.transform)


def resolve(rules, deed_code, story):
    """deed_code + story (the deed-side floor label) -> BIM key str, or HOLD.

    rules: a HouseholdMappingRules from household_mapping_loader.load_rules.
    Matching and the floor gate are NFKC-normalized on both sides."""
    deed = _norm(deed_code)
    floor = _norm(story)

    for stage in rules.resolution_order:
        if stage == "explicit":
            for rule in rules.explicit:
                m = re.match(rule.deed_pattern, deed)
                if m and _norm(rule.floor) == floor:
                    return _apply_transform(rule, deed, m)
        elif stage == "pattern":
            # single catch-all pattern today (identity); a future second
            # pattern will need a match predicate (ADR L2-1 backlog note C).
            for rule in rules.patterns:
                if deed:
                    return _apply_transform(rule, deed, None)
        elif stage == "hold":
            # the YAML holds list (BIM-side declared-missing zones; empty
            # today) - NOT the same axis as the HOLD sentinel below, which
            # marks an unmappable/empty deed input.
            for hold in rules.holds:
                if deed and _norm(hold.get("deed", "")) == deed:
                    return HOLD

    return HOLD
