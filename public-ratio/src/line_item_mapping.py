"""Pure line-item mapping domain logic for public-ratio reconciliation.

This module maps grouped BIM rows to Excel-style line items. It has no
Archicad, MCP, GUI, formula, or area-extraction dependencies.
"""

from __future__ import annotations

from typing import Any

from registry_line_item_helper import make_line_item_from_registry


PRIVATE = "Private"
LIMITED_COMMON = "Limited Common"
GENERAL_COMMON = "General Common"
PARKING = "Parking"
REVIEW_REQUIRED = "Review Required"


ZONE_NAME_TO_LINE_ITEM_ID: dict[str, str] = {
    "\u4f4f\u5b85": "PR_LINE_RESIDENTIAL",
    "\u967d\u81fa": "PR_LINE_BALCONY",
    "\u967d\u53f0": "PR_LINE_BALCONY",
    "\u5e97\u92ea\u8a3a\u6240": "PR_LINE_COMMERCIAL_CLINIC",
    "\u5171\u540c\u51fa\u5165\u7a7a\u9593": "PR_LINE_COMMON_ENTRY",
    "\u5171\u540c\u51fa\u5165\u7a7a\u9593(\u4e0d\u8a08\u5bb9)": "PR_LINE_COMMON_ENTRY_NON_FAR",
    "\u5171\u540c\u51fa\u5165\u7a7a\u9593(\u68af\u5ef3)": "PR_LINE_LOBBY",
    "\u6a5f\u96fb\u8a2d\u5099\u7a7a\u9593": "PR_LINE_MEP",
    "\u516c\u5171\u4f7f\u7528\u7a7a\u9593": "PR_LINE_PUBLIC_USE",
    "\u505c\u8eca\u7a7a\u9593": "PR_LINE_PARKING",
}

CATEGORY_TO_LINE_ITEM_ID: dict[str, str] = {
    "O-5": "PR_LINE_PARKING",
}


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _area(row: dict[str, Any]) -> float:
    value = row.get("total_area", 0.0)
    return float(value) if value not in (None, "") else 0.0


def _map_row(row: dict[str, Any]) -> str | None:
    zone_name = _text(row.get("zone_name"))
    category = _text(row.get("category"))
    coownership = _text(row.get("coownership"))

    if zone_name in ZONE_NAME_TO_LINE_ITEM_ID:
        return ZONE_NAME_TO_LINE_ITEM_ID[zone_name]

    if category == "O-1b" and ("\u5171\u6709" in coownership or "\u5171\u7528" in coownership):
        return "PR_LINE_COMMON_ENTRY_NON_FAR"

    return CATEGORY_TO_LINE_ITEM_ID.get(category)


def map_grouped_rows_to_line_items(grouped_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Map GroupedRow dictionaries to aggregated line items."""

    line_items: dict[tuple[str, str], dict[str, Any]] = {}

    for row in grouped_rows:
        line_item_id = _map_row(row)
        if line_item_id is None:
            mapped = {
                "line_item": REVIEW_REQUIRED,
                "bucket": REVIEW_REQUIRED,
                "total_area": 0.0,
            }
        else:
            mapped = make_line_item_from_registry(line_item_id, 0.0)

        key = (mapped["line_item"], mapped["bucket"])

        if key not in line_items:
            line_items[key] = mapped

        line_items[key]["total_area"] += _area(row)

    return list(line_items.values())
