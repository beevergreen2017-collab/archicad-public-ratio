"""Load and validate the L2 household-code mapping rules (ADR L2-1, schema
L2-1.1).

Structure only: this loads the repo-static rule layer (patterns / explicit /
holds + resolution_order + normalize). It NEVER touches a deed roster or any
per-household data. Loader shape follows registry_loader.py: src/, hard
``import yaml``, ``yaml.safe_load``, a PUBLIC_RATIO_ROOT-relative default
path, frozen dataclasses, and ``ValueError`` on any violation.

It does NOT use _platform/registry_paths: the rule file is a repo asset, not
a case registry (ADR L2-3 amend, ruling 2). registry_paths stays reserved for
locating an EXTERNAL deed table via registry/env, which is not this layer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PUBLIC_RATIO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RULES = PUBLIC_RATIO_ROOT / "rules" / "household_mapping_rules.yaml"

_VALID_STAGES = {"explicit", "pattern", "hold"}
_VALID_TRANSFORMS = {"append_suffix", "to_canonical_then_append"}


@dataclass(frozen=True)
class Pattern:
    id: str
    priority: int
    transform: str
    suffix: str
    provenance: dict
    description: str = ""


@dataclass(frozen=True)
class ExplicitRule:
    id: str
    priority: int
    transform: str
    deed_pattern: str
    floor: str
    to_canonical: str
    suffix: str
    provenance: dict
    description: str = ""


@dataclass(frozen=True)
class HouseholdMappingRules:
    schema_version: str
    normalize: str
    resolution_order: tuple
    patterns: tuple
    explicit: tuple
    holds: tuple


def _require(d: dict, key: str, ctx: str) -> Any:
    if not isinstance(d, dict) or key not in d or d[key] is None:
        raise ValueError("missing required field: %s.%s" % (ctx, key))
    return d[key]


def _require_provenance(d: dict, ctx: str) -> dict:
    p = _require(d, "provenance", ctx)
    if not isinstance(p, dict) or not p.get("source") or not p.get("doc"):
        raise ValueError("provenance incomplete at %s" % ctx)
    return dict(p)


def _validate_transform(transform: str, item: dict, ctx: str,
                        deed_pattern: str = None) -> None:
    """Validate the payload a transform needs, so a bad rule fails at load
    time, not at resolve time. append_suffix needs only suffix (required for
    every rule already); to_canonical_then_append needs a to_canonical with a
    {n} placeholder and a capture group in the deed_pattern to fill it."""
    if transform not in _VALID_TRANSFORMS:
        raise ValueError("%s unknown transform: %r" % (ctx, transform))
    if transform == "to_canonical_then_append":
        tc = str(_require(item, "to_canonical", ctx))
        if "{n}" not in tc:
            raise ValueError(
                "%s.to_canonical must contain the {n} placeholder" % ctx)
        if deed_pattern is not None and re.compile(deed_pattern).groups < 1:
            raise ValueError(
                "%s.match.deed_pattern needs a capture group for {n}" % ctx)


def load_rules(path=None) -> HouseholdMappingRules:
    """Load + validate the mapping rules. path defaults to the shipped
    rules/household_mapping_rules.yaml. Raises ValueError on any structural
    violation (missing section, bad normalize, unknown stage, duplicate id)."""
    rules_path = Path(path) if path else DEFAULT_RULES
    data = yaml.safe_load(rules_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("rules YAML must contain a mapping: %s" % rules_path)

    schema_version = _require(data, "schema_version", "rules")

    normalize = _require(data, "normalize", "rules")
    if normalize != "NFKC":
        raise ValueError("normalize must be NFKC, got %r" % normalize)

    order = _require(data, "resolution_order", "rules")
    if not isinstance(order, list) or not order:
        raise ValueError("resolution_order must be a non-empty list")
    for stage in order:
        if stage not in _VALID_STAGES:
            raise ValueError("resolution_order has unknown stage: %r" % stage)

    patterns_raw = _require(data, "patterns", "rules")
    explicit_raw = _require(data, "explicit", "rules")
    if "holds" not in data:
        raise ValueError("missing required field: rules.holds")
    holds_raw = data.get("holds") or []
    for raw, label in ((patterns_raw, "patterns"), (explicit_raw, "explicit"),
                       (holds_raw, "holds")):
        if not isinstance(raw, list):
            raise ValueError("%s must be a list" % label)

    seen_ids: set = set()

    def _take_id(item: dict, ctx: str) -> str:
        rid = item.get("id") if isinstance(item, dict) else None
        if not rid:
            raise ValueError("%s entry missing id" % ctx)
        if rid in seen_ids:
            raise ValueError("duplicate rule id across sections: %s" % rid)
        seen_ids.add(rid)
        return rid

    patterns = []
    for item in patterns_raw:
        rid = _take_id(item, "patterns")
        ctx = "patterns.%s" % rid
        transform = str(_require(item, "transform", ctx))
        _require(item, "suffix", ctx)
        _validate_transform(transform, item, ctx)
        patterns.append(Pattern(
            id=rid,
            priority=int(_require(item, "priority", ctx)),
            transform=transform,
            suffix=str(item["suffix"]),
            provenance=_require_provenance(item, ctx),
            description=str(item.get("description", ""))))

    explicit = []
    for item in explicit_raw:
        rid = _take_id(item, "explicit")
        ctx = "explicit.%s" % rid
        match = _require(item, "match", ctx)
        transform = str(_require(item, "transform", ctx))
        deed_pattern = str(_require(match, "deed_pattern", ctx + ".match"))
        _require(item, "suffix", ctx)
        _validate_transform(transform, item, ctx, deed_pattern=deed_pattern)
        explicit.append(ExplicitRule(
            id=rid,
            priority=int(_require(item, "priority", ctx)),
            transform=transform,
            deed_pattern=deed_pattern,
            floor=str(_require(match, "floor", ctx + ".match")),
            to_canonical=str(item.get("to_canonical", "")),
            suffix=str(item["suffix"]),
            provenance=_require_provenance(item, ctx),
            description=str(item.get("description", ""))))

    holds = []
    for item in holds_raw:
        _take_id(item, "holds")
        holds.append(dict(item))

    patterns.sort(key=lambda r: (r.priority, r.id))
    explicit.sort(key=lambda r: (r.priority, r.id))

    return HouseholdMappingRules(
        schema_version=str(schema_version),
        normalize=str(normalize),
        resolution_order=tuple(order),
        patterns=tuple(patterns),
        explicit=tuple(explicit),
        holds=tuple(holds))
