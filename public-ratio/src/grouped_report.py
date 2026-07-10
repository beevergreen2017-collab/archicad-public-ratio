"""Pure grouped BIM report domain logic.

This module groups exported ZoneRecord dictionaries. It has no Archicad, MCP,
GUI, formula, or area-extraction dependencies.
"""

from __future__ import annotations

from typing import Any


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _area(record: dict[str, Any]) -> float:
    value = record.get("area", 0.0)
    return float(value) if value not in (None, "") else 0.0


def group_zone_records(zone_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group ZoneRecord dictionaries by zone_name, category, and coownership."""

    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}

    for record in zone_records:
        zone_name = _text(record.get("zone_name"))
        category = _text(record.get("category"))
        coownership = _text(record.get("coownership"))
        key = (zone_name, category, coownership)

        if key not in grouped:
            grouped[key] = {
                "zone_name": zone_name,
                "category": category,
                "coownership": coownership,
                "count": 0,
                "total_area": 0.0,
            }

        grouped[key]["count"] += 1
        grouped[key]["total_area"] += _area(record)

    return list(grouped.values())
