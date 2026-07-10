"""Pure area extraction domain logic for public-ratio calculation.

This module has no Archicad, MCP, CSV, GUI, or property-write dependencies.
"""

from __future__ import annotations

from typing import Any


DEFAULT_IMPORT_PROFILE = {
    "general_common_coownership_terms": ["社區大公"],
    "limited_common_coownership_rules": [
        {"all": ["一部共有"], "any": ["大公", "小公"]},
    ],
    "parking_coownership_terms": ["車公"],
}


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _area(record: dict[str, Any]) -> float:
    value = record.get("area", 0.0)
    return float(value) if value not in (None, "") else 0.0


def _base_review_item(
    record: dict[str, Any],
    *,
    reason: str,
    suggested_bucket: str,
    confidence: str,
) -> dict[str, Any]:
    return {
        "guid": record.get("guid", ""),
        "element_id": record.get("element_id", ""),
        "zone_name": record.get("zone_name", ""),
        "category": record.get("category", ""),
        "story": record.get("story", ""),
        "area": _area(record),
        "reason": reason,
        "suggested_bucket": suggested_bucket,
        "confidence": confidence,
    }


def _matches_limited_common_rule(coownership: str, import_profile: dict[str, Any]) -> bool:
    for rule in import_profile.get("limited_common_coownership_rules", []):
        all_terms = rule.get("all", [])
        any_terms = rule.get("any", [])
        if all(term in coownership for term in all_terms) and any(term in coownership for term in any_terms):
            return True
    return False


def _classify(
    record: dict[str, Any],
    import_profile: dict[str, Any],
) -> tuple[str, dict[str, Any] | None]:
    coownership = _text(record.get("coownership"))
    zone_name = _text(record.get("zone_name"))
    category = _text(record.get("category"))

    # Parking must override coownership because parking is handled by a
    # separate adjustment model even when the source property says common.
    if (
        category == "O-5"
        or "停車空間" in zone_name
        or any(term in coownership for term in import_profile.get("parking_coownership_terms", []))
    ):
        review = _base_review_item(
            record,
            reason="parking_adjustment_required",
            suggested_bucket="Parking",
            confidence="HIGH",
        )
        return "parking", review

    if "專有部分" in coownership:
        return "private", None

    if zone_name in {"住宅", "店鋪診所"}:
        return "private", None

    if category == "J-1" and zone_name in {"陽臺", "陽台"}:
        return "private", None

    if "共同出入空間" in zone_name:
        return "limited_common", None

    if "機電設備空間" in zone_name:
        return "limited_common", None

    if _matches_limited_common_rule(coownership, import_profile):
        return "limited_common", None

    if "公共使用空間" in zone_name:
        return "general_common", None

    if any(term in coownership for term in import_profile.get("general_common_coownership_terms", [])):
        return "general_common", None

    if "全部共有" in coownership:
        return "general_common", None

    review = _base_review_item(
        record,
        reason="unresolved_area_bucket",
        suggested_bucket="Review Required",
        confidence="UNCLASSIFIED",
    )
    return "review_required", review


def extract_area_buckets(
    zone_records: list[dict[str, Any]],
    import_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract public-ratio area buckets from ZoneRecord dictionaries."""

    profile = import_profile or DEFAULT_IMPORT_PROFILE
    result: dict[str, Any] = {
        "private_area": 0.0,
        "limited_common_area": 0.0,
        "general_common_area": 0.0,
        "parking_area": 0.0,
        "review_required_area": 0.0,
        "review_items": [],
    }

    for record in zone_records:
        bucket, review_item = _classify(record, profile)
        area = _area(record)
        if bucket == "private":
            result["private_area"] += area
        elif bucket == "limited_common":
            result["limited_common_area"] += area
        elif bucket == "general_common":
            result["general_common_area"] += area
        elif bucket == "parking":
            result["parking_area"] += area
        else:
            result["review_required_area"] += area

        if bucket == "review_required" and review_item is not None:
            result["review_items"].append(review_item)

    return result
