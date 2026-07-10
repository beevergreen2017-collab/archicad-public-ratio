#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Live public-ratio gather + compute orchestration (ADR-005 D4/D7).

The single orchestration the panel runs. Under Option C (ADR-005 A1) the
panel publishes this result to a sidecar JSON and the MCP tool only reads
that file - so this is also the one place the published number is computed.

Reader-agnostic: read_zones + get_stories_map come from an injected reader
(ACLive in the live panel, StaticReader in mock mode and tests), so this
module never imports the Archicad connection layer and stays fixture-
testable; compute stays Archicad-agnostic underneath.

gather_and_compute(registry, reader) runs the live pipeline:
  read -> story filter (anchor whitelist, loud fail) -> aggregate ->
  ratio -> registered ratio -> T3 checks, plus the three-light states and
  the filter report. It returns a ResultBundle; to_sidecar_dict() is the
  Option C published envelope payload (D7), ensure_ascii on write.
"""

from dataclasses import dataclass
from typing import Any, List, Optional

import compute
import t3_checks
from read_live import read_live
from sidecar import publish_sidecar

SCHEMA_VERSION = "pr-result-1"

_EMPTY_FSTATS = {"anchor_zones": 0, "anchor_area": 0.0,
                 "story_zones": 0, "story_area": 0.0,
                 "category_zones": 0, "category_area": 0.0}


class StaticReader:
    """A reader returning canned zones / stories - for mock mode and
    fixture-injected tests. Mirrors the ACLive reader surface the pipeline
    uses (read_zones + get_stories_map); ignores the live read arguments."""

    def __init__(self, zones, stories_map=None, story_heights=None):
        self._zones = list(zones)
        self._stories = dict(stories_map or {})
        self._heights = dict(story_heights or {})

    def read_zones(self, *args, **kwargs):
        return list(self._zones)

    def get_stories_map(self):
        return dict(self._stories)

    def get_story_heights(self):
        # SYA4 DECORATION: canned per-index heights for mock/fixture tests;
        # empty by default so existing StaticReader callers stay byte-identical.
        return dict(self._heights)


@dataclass
class ResultBundle:
    registry: Any
    zones: Optional[list]
    total_zones: int
    fstats: Optional[dict]
    filter_report: List[str]
    agg: Any
    rr: Any
    ratio_trusted: Optional[float]
    reg_rr: Optional[dict]
    checks: list
    error: Optional[str]

    def to_sidecar_dict(self) -> dict:
        """The published bundle payload (Option C). Pure data, ensure_ascii
        on write. Derived values only - never the raw wrapper objects."""
        rr = self.rr
        reg = self.reg_rr
        pr = rr.public_ratio if rr is not None else None
        regr = reg["public_ratio"] if reg else None
        gap = None
        if pr is not None and regr is not None:
            gap = (pr - regr) * 100.0
        sf = getattr(self.registry, "story_filter", None)
        f = self.fstats or {}
        return {
            "public_ratio": pr,
            "public_ratio_percent": (pr * 100.0) if pr is not None else None,
            # the panel's big number is gated on ratio_trusted (plain only
            # when every zone is classified); the sidecar must carry the same
            # gate so the MCP tool does not show a number the panel hides.
            "ratio_trusted": self.ratio_trusted is not None,
            "registered_ratio": regr,
            "registered_ratio_percent": ((regr * 100.0)
                                         if regr is not None else None),
            "bim_minus_registered_pp": gap,
            "exclusive_total": rr.exclusive_total if rr is not None else None,
            "common_total": rr.common_total if rr is not None else None,
            "pool_effective": (dict(rr.pool_effective)
                               if rr is not None else {}),
            "pool_factors": dict(rr.pool_factors) if rr is not None else {},
            "filter": {
                "anchor_name": sf.anchor_name if sf is not None else None,
                "filtered_below": {"zones": f.get("anchor_zones", 0),
                                   "area_m2": f.get("anchor_area", 0.0)},
                "blacklist_excluded": {"zones": f.get("story_zones", 0),
                                       "area_m2": f.get("story_area", 0.0)},
                "category_excluded": {"zones": f.get("category_zones", 0),
                                      "area_m2": f.get("category_area", 0.0)},
                "report_lines": list(self.filter_report),
            },
            "lights": [c.to_dict() for c in self.checks],
            "zone_counts": {
                "total": self.total_zones,
                "kept": (len(self.zones) if self.zones is not None else 0),
                "unclassified": (self.agg.unclassified_count
                                 if self.agg is not None else None),
            },
            "error": self.error,
        }


def gather_and_compute(registry, reader, progress=None) -> ResultBundle:
    """Thin wrapper kept for existing callers/tests (byte-identical): the
    platform live-read step then the public-ratio compute step. Splitting
    the two lets the panel read once and fan out (U1) without forking.
    reader supplies read_zones(...) + get_stories_map(); the caller owns the
    reader's connection lifecycle."""
    raw, stories_map, read_status = read_live(
        reader, registry.live_binding,
        registry.story_filter is not None, progress=progress)
    return compute_public_ratio_live(raw, stories_map, read_status, registry)


def compute_public_ratio_live(raw, stories_map, read_status,
                              registry) -> ResultBundle:
    """The public-ratio compute step over an already-read (raw, stories_map)
    pair: story filter (anchor whitelist, loud fail) -> aggregate -> ratio ->
    registered ratio -> T3. Archicad-agnostic - it never touches a reader.

    read_status carries the transient stories read failure surfaced by
    read_live. An EMPTY stories table while a story_filter is configured is a
    GetStories / Tapir read failure - NOT proof that anchor FS is absent - so
    it stays distinct from anchor-not-found (which would also overwrite the
    last good published result); anchor-not-found is decided here, by the
    step that knows the registry."""
    lb = registry.live_binding
    total_zones = len(raw)

    agg = None
    filter_report = []
    error = None
    if read_status["stories_unreadable"]:
        error = ("could not read the stories table (GetStories/Tapir); "
                 "cannot resolve anchor '%s' - refresh, or check the "
                 "Add-On / connection" % registry.story_filter.anchor_name)
        kept = None
        fstats = dict(_EMPTY_FSTATS)
    else:
        kept, fstats, ferr = compute.apply_story_filters(
            raw, stories_map, registry.story_filter,
            lb.story_exclude, lb.category_map)
        if ferr:
            # loud config failure: never aggregate behind a broken anchor.
            error = ferr
            kept = None
        else:
            filter_report = compute.format_filter_report(
                registry.story_filter, fstats)
            agg = compute.aggregate_zones(kept, lb.pool_map)

    # PR tail is SKIPPED on a massing-only registry (shares/golden None) so
    # bundle.zones (from apply_story_filters) is produced without PR config;
    # a PR registry (shares/golden present) runs the tail exactly as before
    # (byte-identical). registered_ratio already guards registered_areas None.
    rr = (compute.compute_ratio(registry, agg)
          if agg is not None and registry.shares is not None else None)
    ratio_trusted = None
    # display contract: trusted ratio only when every zone is classified.
    if agg is not None and agg.unclassified_count == 0 and rr is not None:
        ratio_trusted = rr.public_ratio

    reg_rr = compute.registered_ratio(registry)
    checks = (t3_checks.run_all(registry, agg)
              if registry.golden is not None else [])

    return ResultBundle(
        registry=registry, zones=kept, total_zones=total_zones,
        fstats=fstats, filter_report=filter_report, agg=agg, rr=rr,
        ratio_trusted=ratio_trusted, reg_rr=reg_rr, checks=checks,
        error=error)


def publish_result_sidecar(registry_dir, case_id, bundle, computed_at,
                           model_hint=None) -> str:
    """Re-export shim (P1b): build the Option C pr-result-1 envelope from the
    bundle (schema_version / case_id / computed_at / model_hint + bundle) and
    delegate the atomic, ASCII-safe write to the platform sidecar. Kept at
    this name/signature so existing importers (panel, tests) do not break;
    the envelope content and shape are unchanged."""
    payload = {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "computed_at": computed_at,
        "model_hint": model_hint,
    }
    payload.update(bundle.to_sidecar_dict())
    return publish_sidecar(registry_dir, case_id, payload)
