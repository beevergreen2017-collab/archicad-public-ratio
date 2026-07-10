"""Pure bucket aggregation domain logic for public-ratio calculation."""

from __future__ import annotations

from typing import Any


PRIVATE = "Private"
LIMITED_COMMON = "Limited Common"
GENERAL_COMMON = "General Common"
PARKING = "Parking"
REVIEW_REQUIRED = "Review Required"


def _area(line_item: dict[str, Any]) -> float:
    value = line_item.get("total_area", 0.0)
    return float(value) if value not in (None, "") else 0.0


def aggregate_line_items_to_buckets(line_items: list[dict[str, Any]]) -> dict[str, float]:
    """Aggregate LineItem dictionaries into public-ratio area buckets."""

    buckets = {
        "private_area": 0.0,
        "limited_common_area": 0.0,
        "general_common_area": 0.0,
        "parking_area": 0.0,
        "review_required_area": 0.0,
    }

    for item in line_items:
        bucket = item.get("bucket", "")
        area = _area(item)

        if bucket == PRIVATE:
            buckets["private_area"] += area
        elif bucket == LIMITED_COMMON:
            buckets["limited_common_area"] += area
        elif bucket == GENERAL_COMMON:
            buckets["general_common_area"] += area
        elif bucket == PARKING:
            buckets["parking_area"] += area
        else:
            buckets["review_required_area"] += area

    return buckets
