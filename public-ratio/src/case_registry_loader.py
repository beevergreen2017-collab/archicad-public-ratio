#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Case registry loader: the single hard gate for registered facts.

Module name note: this loads a per-CASE registry JSON (shares / golden /
tolerances / registered_areas / live_binding). It is distinct from
src/registry_loader.py, which loads the canonical YAML bucket / line-item
metadata. The two never share a module name; importers may alias this as
`import case_registry_loader as registry_loader`.

Responsibility assignment (LIVE_PANEL_SPEC.md section 4):
  * Loader = hard gate. Registered shares MUST be present, integer, and
    close exactly at load time. Any violation raises RegistryError; the
    panel must not open in live mode with a broken registry.
  * NO defaults, ever. A missing optional fact stays None and is
    surfaced downstream as NOT_CONNECTED (grey), never invented here.
  * T3-1 re-verifies closure independently at display time (two-way
    self-audit). Loader passing is not proof for the UI.
  * Live zone data does NOT pass through this loader; it enters via
    ac_live and is judged by T3-2 / T3-3.

Required registry fields (hard):
  case_id, shares{residential,parking,denominator} as integers with
  provenance, golden.public_ratio with provenance, tolerances.
Tracked-but-nullable (grey drivers):
  registered_areas.exclusive_total, registered_areas.pools.*
Live binding (needed only for live mode):
  live_binding.area_property, live_binding.classify_property,
  live_binding.pool_map
"""

import json
from dataclasses import dataclass, field
from typing import Dict, Optional, Any


class RegistryError(Exception):
    pass


@dataclass
class Shares:
    residential: int
    parking: int
    denominator: int
    provenance: Dict[str, Any]


@dataclass
class Golden:
    public_ratio: Optional[float]
    provenance: Dict[str, Any]


@dataclass
class Tolerances:
    area_m2: float
    ratio_pp: float
    provenance: Dict[str, Any]


@dataclass
class RegisteredAreas:
    exclusive_total: Optional[float]
    exclusive_main: Optional[float]
    exclusive_balcony: Optional[float]
    pools: Dict[str, Optional[dict]]
    provenance: Dict[str, Any]


@dataclass
class T32Tolerances:
    """Per-item acceptance tolerances for the T3-2 area-chain check.

    policy == "per_item_abs": each registered figure has its own absolute
    tolerance (m2). items_m2 keys are friendly pool/figure names (for
    display); figure_map binds each friendly key to the check's internal
    figure id (exclusive_main / exclusive_balcony / a pool key), so the
    check stays free of magic name guessing. tol_by_figure is the resolved
    {figure id -> tolerance m2} lookup the check actually reads.
    """
    policy: str
    multiplier: Optional[float]
    items_m2: Dict[str, float]
    figure_map: Dict[str, str]
    tol_by_figure: Dict[str, float]
    name_by_figure: Dict[str, str]
    provenance: Any


@dataclass
class StoryFilter:
    """Whitelist-by-anchor story scope (replaces the name blacklist).

    mode == "min_story_anchor": keep only zones whose home story index is
    at/above the story named anchor_name (e.g. "FS", the raft foundation),
    matching the office Archicad-schedule convention (home story >= FS).
    The anchor is stored by NAME, not index: inserting/deleting stories
    renumbers indices, but the name is resolved at runtime from GetStories.
    Anchor-not-found is a loud failure, never a silent keep-all.
    """
    mode: str
    anchor_name: str
    provenance: Any


@dataclass
class LiveBinding:
    area_property: Optional[str]
    classify_property: Optional[str]
    balcony_area_property: list = field(default_factory=list)
    story_property: Optional[str] = None
    story_exclude: list = field(default_factory=list)
    category_property: Optional[str] = None
    category_map: Dict[str, str] = field(default_factory=dict)
    unit_gdl_param: Optional[str] = None
    pool_map: Dict[str, str] = field(default_factory=dict)
    htype_property: Optional[str] = None
    massing_binding: Dict[str, str] = field(default_factory=dict)
    massing_per_building: bool = False   # massing-per-building route: the massing fan-
    # out through massing_per_building (棟別 partition) instead of the model-wide
    # massing_from_kept. Default False -> every existing case byte-identical.


@dataclass
class Registry:
    case_id: str
    # PR config (shares/golden/tolerances) is None on a MASSING-ONLY registry
    # (massing-only registry): the massing pipeline needs none of it. PR registries always
    # carry all three (loader hard-gate unchanged for them).
    shares: Optional[Shares]
    golden: Optional[Golden]
    tolerances: Optional[Tolerances]
    registered_areas: Optional[RegisteredAreas]
    live_binding: Optional[LiveBinding]
    pool_share_basis: Dict[str, str] = field(default_factory=dict)
    display: Dict[str, Any] = field(default_factory=dict)
    t3_2_tolerances: Optional[T32Tolerances] = None
    story_filter: Optional[StoryFilter] = None
    massing_golden: Optional[Dict[str, Any]] = None


def _require(d: dict, key: str, ctx: str):
    if key not in d or d[key] is None:
        raise RegistryError("missing required field: %s.%s" % (ctx, key))
    return d[key]


def _require_provenance(d: dict, ctx: str) -> Dict[str, Any]:
    p = _require(d, "provenance", ctx)
    for k in ("source", "doc"):
        if not p.get(k):
            raise RegistryError(
                "provenance incomplete (%s) at %s" % (k, ctx))
    return p


def load(path: str) -> Registry:
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    case_id = _require(raw, "case_id", "registry")

    # Loader gate BRANCHES (not weakened): a registry WITH shares is a public-
    # ratio registry and hard-gates shares/golden/tolerances exactly as before.
    # A registry that OMITS shares is a MASSING-ONLY kind - it needs no
    # PR config, but MUST declare live_binding.massing_per_building=true, or it is
    # neither PR nor massing and fails loud (no half-registry slips through).
    if raw.get("shares") is None:
        lbd0 = raw.get("live_binding") or {}
        if not bool(lbd0.get("massing_per_building", False)):
            raise RegistryError(
                "registry has no PR 'shares' and is not massing-only "
                "(set live_binding.massing_per_building=true for a massing-only "
                "registry, or provide shares/golden/tolerances for a PR one)")
        shares = golden = tolerances = None
    else:
        sd = _require(raw, "shares", "registry")
        sp = _require_provenance(sd, "shares")
        vals = {}
        for k in ("residential", "parking", "denominator"):
            v = _require(sd, k, "shares")
            if not isinstance(v, int) or isinstance(v, bool):
                raise RegistryError(
                    "shares.%s must be integer, got %r" % (k, v))
            vals[k] = v
        if vals["residential"] + vals["parking"] != vals["denominator"]:
            raise RegistryError(
                "shares do not close: %d + %d != %d"
                % (vals["residential"], vals["parking"], vals["denominator"]))
        shares = Shares(vals["residential"], vals["parking"],
                        vals["denominator"], sp)

        gd = _require(raw, "golden", "registry")
        gp = _require_provenance(gd, "golden")
        golden = Golden(gd.get("public_ratio"), gp)

        td = _require(raw, "tolerances", "registry")
        tp = _require_provenance(td, "tolerances")
        tolerances = Tolerances(float(_require(td, "area_m2", "tolerances")),
                                float(_require(td, "ratio_pp", "tolerances")),
                                tp)

    registered_areas = None
    rad = raw.get("registered_areas")
    if rad is not None:
        rap = _require_provenance(rad, "registered_areas")
        pools = {}
        for k, v in (rad.get("pools") or {}).items():
            if v is None:
                pools[k] = None
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                pools[k] = {"raw": float(v)}
            elif isinstance(v, dict):
                entry = {}
                if isinstance(v.get("raw"), (int, float)):
                    entry["raw"] = float(v["raw"])
                if isinstance(v.get("effective"), (int, float)):
                    entry["effective"] = float(v["effective"])
                pools[k] = entry if entry else None
            else:
                raise RegistryError(
                    "registered_areas.pools.%s must be number, null, or "
                    "{raw/effective}" % k)
        registered_areas = RegisteredAreas(
            rad.get("exclusive_total"),
            rad.get("exclusive_main"),
            rad.get("exclusive_balcony"),
            pools,
            rap)

    live_binding = None
    lbd = raw.get("live_binding")
    if lbd is not None:
        bal = lbd.get("balcony_area_property")
        if bal is None:
            bal_list = []
        elif isinstance(bal, str):
            bal_list = [bal]
        elif isinstance(bal, list):
            bal_list = [str(x) for x in bal]
        else:
            raise RegistryError(
                "live_binding.balcony_area_property must be a string or "
                "a list of strings")
        co = lbd.get("category_overrides") or {}
        cat_map = dict(co.get("map") or {})
        for k, v in cat_map.items():
            if v != "EXCLUDED":
                raise RegistryError(
                    "category_overrides.map.%s: only EXCLUDED is "
                    "supported, got %r" % (k, v))
        mb_raw = lbd.get("massing_binding") or {}
        if not isinstance(mb_raw, dict):
            raise RegistryError(
                "live_binding.massing_binding must be an object "
                "{field_key: property_name}")
        massing_binding = {str(k): str(v) for k, v in mb_raw.items()}
        live_binding = LiveBinding(
            lbd.get("area_property"),
            lbd.get("classify_property"),
            bal_list,
            lbd.get("story_property"),
            list(lbd.get("story_exclude") or []),
            co.get("property"),
            cat_map,
            lbd.get("unit_gdl_param"),
            dict(lbd.get("pool_map") or {}),
            htype_property=lbd.get("htype_property"),
            massing_binding=massing_binding,
            massing_per_building=bool(lbd.get("massing_per_building", False)))

    pool_share_basis = dict(raw.get("pool_share_basis") or {})
    for k, v in pool_share_basis.items():
        if v not in ("registry_residential_share", "full"):
            raise RegistryError(
                "pool_share_basis.%s invalid value: %r" % (k, v))

    t3_2_tolerances = _parse_t3_2_tolerances(raw.get("t3_2_tolerances"))
    story_filter = _parse_story_filter(raw.get("story_filter"))
    massing_golden = _parse_massing_golden(raw.get("massing_golden"))

    return Registry(case_id, shares, golden, tolerances,
                    registered_areas, live_binding, pool_share_basis,
                    dict(raw.get("display") or {}),
                    t3_2_tolerances, story_filter, massing_golden)


def _parse_massing_golden(mgd):
    """Optional node. Absent -> None (massing publishes without a permit
    cross-check; reconcile.golden / schedule_cap_delta stay null). Present ->
    validate provenance and pass the numeric permit figures through. The
    building-permit 容積 (far_floor_area) is the cross-check baseline; the gap
    to the BIM far_direct is the 162-2 梯廳 schedule cap (D-SYA1.8, not
    element-readable). Numbers only; massing.massing_from_kept reads the
    known keys and ignores provenance.
    """
    if mgd is None:
        return None
    if not isinstance(mgd, dict):
        raise RegistryError("massing_golden must be an object")
    if not mgd.get("provenance"):
        raise RegistryError("massing_golden.provenance is required")
    for k in ("total_floor_area", "far_floor_area", "hall_c4",
              "far_exclude_f2"):
        v = mgd.get(k)
        if v is not None and (isinstance(v, bool)
                              or not isinstance(v, (int, float))):
            raise RegistryError(
                "massing_golden.%s must be a number" % k)
    return dict(mgd)


def _parse_story_filter(sfd):
    """Optional node. Absent -> None (story scope falls back to the legacy
    live_binding.story_exclude name blacklist; old cases unchanged, same
    fallback discipline as t3_2_tolerances). Present -> validate.
    """
    if sfd is None:
        return None
    mode = _require(sfd, "mode", "story_filter")
    if mode != "min_story_anchor":
        raise RegistryError(
            "story_filter.mode unsupported: %r (only min_story_anchor)"
            % mode)
    anchor = _require(sfd, "anchor_name", "story_filter")
    if not isinstance(anchor, str) or not anchor.strip():
        raise RegistryError(
            "story_filter.anchor_name must be a non-empty string")
    if not sfd.get("provenance"):
        raise RegistryError("story_filter.provenance is required")
    return StoryFilter(mode, anchor, sfd["provenance"])


def _parse_t3_2_tolerances(t32d):
    """Optional node. Absent -> None (T3-2 falls back to the single
    tolerances.area_m2 dial). Present -> validate and resolve the
    {figure id -> tolerance m2} lookup the check reads.
    """
    if t32d is None:
        return None
    policy = _require(t32d, "policy", "t3_2_tolerances")
    if policy != "per_item_abs":
        raise RegistryError(
            "t3_2_tolerances.policy unsupported: %r (only per_item_abs)"
            % policy)
    if not t32d.get("provenance"):
        raise RegistryError("t3_2_tolerances.provenance is required")
    items_raw = _require(t32d, "items_m2", "t3_2_tolerances")
    if not isinstance(items_raw, dict) or not items_raw:
        raise RegistryError(
            "t3_2_tolerances.items_m2 must be a non-empty object")
    fmap = _require(t32d, "figure_map", "t3_2_tolerances")
    if not isinstance(fmap, dict):
        raise RegistryError("t3_2_tolerances.figure_map must be an object")
    items = {}
    tol_by_figure = {}
    name_by_figure = {}
    for k, v in items_raw.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
            raise RegistryError(
                "t3_2_tolerances.items_m2.%s must be a non-negative number"
                % k)
        fig = fmap.get(k)
        if not fig:
            raise RegistryError(
                "t3_2_tolerances.figure_map missing mapping for item: %s"
                % k)
        items[k] = float(v)
        tol_by_figure[str(fig)] = float(v)
        name_by_figure[str(fig)] = str(k)
    mult = t32d.get("multiplier")
    multiplier = (float(mult)
                  if isinstance(mult, (int, float))
                  and not isinstance(mult, bool) else None)
    return T32Tolerances(policy, multiplier, items, dict(fmap),
                         tol_by_figure, name_by_figure,
                         t32d["provenance"])
