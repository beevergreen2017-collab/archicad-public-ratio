#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Explicit public-ratio computation (formula id: PR-1).

Formula (explicit, never hidden in UI code):

    pool_effective(p) = pool_raw_area(p) * factor(p)
    factor(p)         = shares.residential / shares.denominator
                        if p.share_basis == "registry_residential_share"
                        else 1.0
    common_total      = sum of pool_effective over all pools
    exclusive_total   = sum of zones mapped to EXCLUSIVE_MAIN
                        + EXCLUSIVE_BALCONY
    public_ratio      = common_total / (exclusive_total + common_total)

The registered-share model replaces any magic divisor: the only share
factor allowed is the case-level registered original value
(e.g. 29,020 / 100,000), loaded and closure-validated by registry_loader.

This module is import-safe for the kuma-archicad MCP server: a future
`compute_public_ratio` tool should call aggregate_zones + compute_ratio
and serialize the result, so panel and MCP share one implementation.
"""

import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Any

EXCLUSIVE_MAIN = "EXCLUSIVE_MAIN"
EXCLUSIVE_BALCONY = "EXCLUSIVE_BALCONY"
EXCLUDED = "EXCLUDED"
RESERVED_TARGETS = (EXCLUSIVE_MAIN, EXCLUSIVE_BALCONY, EXCLUDED)


@dataclass
class LiveAggregate:
    exclusive_main: float = 0.0
    exclusive_balcony: float = 0.0
    pool_raw: Dict[str, float] = field(default_factory=dict)
    excluded_total: float = 0.0
    zone_count: int = 0
    unclassified_count: int = 0
    unclassified_values: Set[str] = field(default_factory=set)

    @property
    def exclusive_total(self) -> float:
        return self.exclusive_main + self.exclusive_balcony


@dataclass
class RatioResult:
    public_ratio: Optional[float]
    exclusive_total: float
    common_total: float
    pool_effective: Dict[str, float]
    pool_factors: Dict[str, float]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "formula_id": "PR-1",
            "public_ratio": self.public_ratio,
            "exclusive_total": self.exclusive_total,
            "common_total": self.common_total,
            "pool_effective": dict(self.pool_effective),
            "pool_factors": dict(self.pool_factors),
        }


def aggregate_zones(zones: List[dict], pool_map: Dict[str, str]) -> LiveAggregate:
    """Fold raw zone rows into pool/exclusive aggregates.

    zones: [{"guid": str, "area": float, "class_value": str}, ...]
    pool_map: classification value -> target, where target is one of
              EXCLUSIVE_MAIN / EXCLUSIVE_BALCONY / EXCLUDED / <pool key>.
    Unmapped class values are counted, never silently dropped.
    """
    agg = LiveAggregate()
    for z in zones:
        area = z.get("area")
        if area is None:
            agg.unclassified_count += 1
            agg.unclassified_values.add("<no-area>")
            continue
        agg.zone_count += 1
        cv = z.get("class_value")
        target = pool_map.get(cv) if cv is not None else None
        if target is None:
            agg.unclassified_count += 1
            agg.unclassified_values.add(str(cv))
        elif target == EXCLUSIVE_MAIN:
            agg.exclusive_main += area
            b = z.get("balcony")
            if b:
                agg.exclusive_balcony += b
        elif target == EXCLUSIVE_BALCONY:
            agg.exclusive_balcony += area
        elif target == EXCLUDED:
            agg.excluded_total += area
        else:
            agg.pool_raw[target] = agg.pool_raw.get(target, 0.0) + area
    return agg


def compute_ratio(registry, agg: LiveAggregate) -> RatioResult:
    """Apply formula PR-1. Returns public_ratio None when undefined."""
    factors: Dict[str, float] = {}
    effective: Dict[str, float] = {}
    share_factor = (float(registry.shares.residential)
                    / float(registry.shares.denominator))
    for pool_key, raw in agg.pool_raw.items():
        basis = registry.pool_share_basis.get(pool_key, "full")
        f = share_factor if basis == "registry_residential_share" else 1.0
        factors[pool_key] = f
        effective[pool_key] = raw * f
    common_total = sum(effective.values())
    exclusive_total = agg.exclusive_total
    denom = exclusive_total + common_total
    ratio = (common_total / denom) if denom > 0 else None
    return RatioResult(ratio, exclusive_total, common_total,
                       effective, factors)


def pool_factor(registry, pool_key: str) -> float:
    basis = registry.pool_share_basis.get(pool_key, "full")
    # shares is None on a massing-only registry; the residential-share basis is
    # a PR concept, so degrade to the neutral 1.0 rather than deref None.
    if basis == "registry_residential_share" and registry.shares is not None:
        return (float(registry.shares.residential)
                / float(registry.shares.denominator))
    return 1.0


def registered_ratio(registry):
    """Public ratio implied by the REGISTERED facts alone (formula PR-1
    applied to registry data). Returns dict or None when facts missing.
    This is the registry-internal consistency value that T3-3 compares
    against golden; the live BIM ratio is a separate measurement track
    (different measurement convention) and is displayed alongside."""
    ra = registry.registered_areas
    if ra is None or ra.exclusive_total is None or not ra.pools:
        return None
    common = 0.0
    for k, entry in ra.pools.items():
        if not entry:
            return None
        if "raw" in entry:
            common += entry["raw"] * pool_factor(registry, k)
        elif "effective" in entry:
            common += entry["effective"]
        else:
            return None
    total = ra.exclusive_total + common
    if total <= 0:
        return None
    return {"public_ratio": common / total,
            "common_effective": common,
            "registered_total": total}


def exclusive_breakdown(zones, pool_map):
    """Group EXCLUSIVE_MAIN zones by story -> unit, summing main and
    balcony areas. Returns (ordered story list, nested dict):
      {story: {"main": x, "balcony": y, "count": n,
               "units": {unit: {"main", "balcony", "count"}}}}
    Stories keep first-appearance order; missing labels show as "-".
    """
    order = []
    out = {}
    for z in zones:
        cv = z.get("class_value")
        if cv is None or pool_map.get(cv) != EXCLUSIVE_MAIN:
            continue
        story = z.get("story") or "-"
        unit = z.get("unit") or "-"
        area = z.get("area") or 0.0
        bal = z.get("balcony") or 0.0
        if story not in out:
            out[story] = {"main": 0.0, "balcony": 0.0, "count": 0,
                          "units": {}}
            order.append(story)
        s = out[story]
        s["main"] += area
        s["balcony"] += bal
        s["count"] += 1
        u = s["units"].setdefault(unit, {"main": 0.0, "balcony": 0.0,
                                         "count": 0})
        u["main"] += area
        u["balcony"] += bal
        u["count"] += 1
    return order, out


def filter_zones(zones, story_exclude=None, category_map=None):
    """Apply scope filters BEFORE aggregation, mirroring the schedule
    conventions:
      story_exclude: story-name values to drop entirely (e.g. the
        non-built standard floor used as the 7F-12F template); dropping
        the zone also drops its stamp balcony params - no double count.
      category_map: {zone-category value: "EXCLUDED"} - e.g. balcony
        zones (category = balcony) whose floor area must NOT enter the
        main-area sum because balcony area is carried by stamp params.
    Returns (kept_zones, stats) where stats reports what was excluded,
    so the panel can display the exclusions transparently.
    """
    # whitespace-insensitive matching: story names and category codes
    # coming from the model may carry stray leading/trailing blanks.
    story_exclude = {str(s).strip() for s in (story_exclude or [])}
    category_map = {str(k).strip(): v
                    for k, v in (category_map or {}).items()}
    kept = []
    stats = {"story_zones": 0, "story_area": 0.0,
             "category_zones": 0, "category_area": 0.0}
    for z in zones:
        a = z.get("area") or 0.0
        st = z.get("story")
        if st is not None and str(st).strip() in story_exclude:
            stats["story_zones"] += 1
            stats["story_area"] += a
            continue
        cat = z.get("category")
        if cat is not None and \
                category_map.get(str(cat).strip()) == "EXCLUDED":
            stats["category_zones"] += 1
            stats["category_area"] += a
            continue
        kept.append(z)
    return kept, stats


def normalize_story_name(value):
    """NFKC-normalize and trim a story name for matching, so full-width
    and stray-whitespace variants from the model collapse to one form."""
    return unicodedata.normalize("NFKC", str(value)).strip()


def resolve_anchor_index(stories_map, anchor_name):
    """Resolve a story name to its floor index.

    stories_map: {floor_index: story_name} (e.g. from GetStories), injected
    as a plain dict so this is testable without Archicad. Matching is
    NFKC + trim exact (normalize_story_name). Returns the int floor index,
    or None when no story matches - the caller MUST treat None as a loud
    failure, never a silent keep-all."""
    target = normalize_story_name(anchor_name)
    for idx, name in (stories_map or {}).items():
        if normalize_story_name(name) == target:
            return idx
    return None


def filter_below_anchor(zones, anchor_index):
    """Keep zones whose story_index >= anchor_index. Returns (kept, stats)
    with stats = {anchor_zones, anchor_area} reporting what was dropped
    below the anchor. Zones with no story_index are kept (the anchor only
    drops zones it can place below the line; unplaceable zones surface
    downstream as unclassified rather than being silently dropped here)."""
    kept = []
    dropped_n = 0
    dropped_area = 0.0
    for z in zones:
        si = z.get("story_index")
        if si is not None and si < anchor_index:
            dropped_n += 1
            dropped_area += (z.get("area") or 0.0)
            continue
        kept.append(z)
    return kept, {"anchor_zones": dropped_n, "anchor_area": dropped_area}


def apply_story_filters(zones, stories_map, story_filter,
                        story_exclude=None, category_map=None):
    """The whole story-scope filter step, run BEFORE aggregation.

    story_filter: a StoryFilter (mode min_story_anchor, anchor_name) or
      None. When set, the anchor is resolved in stories_map and zones below
      it are dropped (>= anchor kept, FS layer included). Anchor not found
      -> LOUD FAILURE: returns (None, stats, "anchor story not found:
      <name>"); the caller must show a red light and NOT aggregate. Never
      silently keeps all zones.
    story_exclude / category_map: the legacy name blacklist. With both the
      anchor and the blacklist present they INTERSECT: anchor first, then
      blacklist (the blacklist is the escape hatch for junk that sits above
      the anchor). Only the blacklist -> current behavior unchanged.
    Returns (kept_zones, stats, error). stats always carries anchor_zones/
      anchor_area and story_zones/story_area + category_* so exclusions are
      always on display."""
    stats = {"anchor_zones": 0, "anchor_area": 0.0,
             "story_zones": 0, "story_area": 0.0,
             "category_zones": 0, "category_area": 0.0,
             "anchor_index": None}
    kept = list(zones)
    if story_filter is not None:
        idx = resolve_anchor_index(stories_map, story_filter.anchor_name)
        if idx is None:
            return None, stats, ("anchor story not found: %s"
                                 % story_filter.anchor_name)
        # expose the SINGLE FS resolution (D-W3.3): downstream (the per-building
        # massing wrapper) reuses this idx, never re-resolving the anchor.
        stats["anchor_index"] = idx
        kept, astats = filter_below_anchor(kept, idx)
        stats["anchor_zones"] = astats["anchor_zones"]
        stats["anchor_area"] = astats["anchor_area"]
    kept, bstats = filter_zones(kept, story_exclude, category_map)
    stats["story_zones"] = bstats["story_zones"]
    stats["story_area"] = bstats["story_area"]
    stats["category_zones"] = bstats["category_zones"]
    stats["category_area"] = bstats["category_area"]
    return kept, stats, None


def format_filter_report(story_filter, stats):
    """Human-readable filter report lines for the panel / check details.
    Exclusions are always shown (a zero count still prints, so a silenced
    filter stays visible). ASCII only."""
    lines = []
    if story_filter is not None:
        lines.append("filtered below anchor %s: %d zones / %.2f m2"
                     % (story_filter.anchor_name,
                        stats.get("anchor_zones", 0),
                        stats.get("anchor_area", 0.0)))
    if stats.get("story_zones") or stats.get("story_area"):
        lines.append("blacklist excluded: %d zones / %.2f m2"
                     % (stats.get("story_zones", 0),
                        stats.get("story_area", 0.0)))
    if stats.get("category_zones") or stats.get("category_area"):
        lines.append("category excluded: %d zones / %.2f m2"
                     % (stats.get("category_zones", 0),
                        stats.get("category_area", 0.0)))
    return lines


def pool_breakdown(zones, pool_map):
    """Group POOL zones (everything routed to a pool key, i.e. not
    EXCLUSIVE_MAIN) by pool -> story. Returns
      {pool: {"area": x, "count": n,
              "stories": {story: {"area", "count"}},
              "story_order": [...]}}
    """
    out = {}
    for z in zones:
        cv = z.get("class_value")
        if cv is None:
            continue
        target = pool_map.get(cv)
        if target is None or target == EXCLUSIVE_MAIN:
            continue
        story = z.get("story") or "-"
        area = z.get("area") or 0.0
        p = out.setdefault(target, {"area": 0.0, "count": 0,
                                    "stories": {}, "story_order": []})
        p["area"] += area
        p["count"] += 1
        if story not in p["stories"]:
            p["stories"][story] = {"area": 0.0, "count": 0}
            p["story_order"].append(story)
        s = p["stories"][story]
        s["area"] += area
        s["count"] += 1
    return out
