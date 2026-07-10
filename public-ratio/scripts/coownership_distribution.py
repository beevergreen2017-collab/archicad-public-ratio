#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only co-ownership distribution report."""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


OUTPUT_PATH = Path("reports/coownership_distribution.csv")
TARGET_PROPERTY_NAME = "區分所有"
BLANK_VALUES = {"", "---", "None", "null"}

PROP_IDX = {
    "area_m2": 266,
    "zone_name": 278,
    "zone_category": 280,
    "elevation": 376,
    "element_id": 560,
    "floor_zone": 641,
}


def _to_dict(value: Any) -> dict[str, Any]:
    if hasattr(value, "to_dict"):
        converted = value.to_dict()
        return converted if isinstance(converted, dict) else {"value": converted}
    if isinstance(value, dict):
        return value
    return {"repr": repr(value)}


def _extract_value(property_value_dict: dict[str, Any]) -> Any:
    value_obj = property_value_dict.get("propertyValue", {})
    status = value_obj.get("status", "")
    if status in {"notAvailable", "notEvaluated", "userUndefined"}:
        return None
    value = value_obj.get("value", value_obj.get("displayValue"))
    if isinstance(value, dict):
        return value.get("displayValue", value.get("nonLocalizedValue", str(value)))
    return value


def _extract_property_name(raw_definition: Any) -> str:
    data = _to_dict(raw_definition)
    definition = data.get("propertyDefinition", data)
    return str(definition.get("name", "")) if isinstance(definition, dict) else ""


def _is_blank(value: Any) -> bool:
    return value is None or str(value).strip() in BLANK_VALUES


def _area(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def _estimate_floor(elevation: Any) -> str:
    if not isinstance(elevation, (int, float)):
        return ""
    if elevation < -0.5:
        return "B?"
    if elevation < 0.5:
        return "1F"
    if elevation < 5.5:
        return "2F"
    return f"{int(round((elevation - 4.5) / 3.25)) + 2}F"


def _building_from_element_id(element_id: Any) -> str:
    text = str(element_id or "").strip()
    if not text:
        return "Unknown"
    first = text[0].upper()
    return first if first in {"A", "B", "C", "D", "E", "F"} else "Unknown"


def _is_private(value: Any) -> bool:
    text = str(value or "")
    return "專有" in text


def _is_common(value: Any) -> bool:
    text = str(value or "")
    return "共有" in text and "專有" not in text


def find_property_id(acc: Any, property_name: str) -> Any:
    property_ids = list(acc.GetAllPropertyIds())
    definitions = acc.GetDetailsOfProperties(property_ids)
    for prop_id, definition in zip(property_ids, definitions):
        if _extract_property_name(definition) == property_name:
            return prop_id
        if property_name in json.dumps(_to_dict(definition), ensure_ascii=False):
            return prop_id
    raise LookupError(f"Property not found: {property_name}")


def read_records() -> list[dict[str, Any]]:
    from archicad import ACConnection  # type: ignore

    conn = ACConnection.connect()
    if conn is None:
        raise RuntimeError("ACConnection.connect() returned None.")
    acc = conn.commands
    coownership_pid = find_property_id(acc, TARGET_PROPERTY_NAME)
    zones = acc.GetElementsByType("Zone")
    all_prop_ids = acc.GetAllPropertyIds()
    ordered_keys = ["area_m2", "zone_name", "zone_category", "elevation", "element_id", "floor_zone"]
    prop_ids = [all_prop_ids[PROP_IDX[key]] for key in ordered_keys if PROP_IDX[key] < len(all_prop_ids)]
    prop_ids.append(coownership_pid)

    records: list[dict[str, Any]] = []
    for start in range(0, len(zones), 100):
        batch = zones[start : start + 100]
        wrappers = acc.GetPropertyValuesOfElements([zone.elementId for zone in batch], prop_ids)
        for wrapper in wrappers:
            raw: dict[str, Any] = {}
            for index, property_value in enumerate(wrapper.to_dict().get("propertyValues", [])):
                if index < len(ordered_keys):
                    raw[ordered_keys[index]] = _extract_value(property_value)
                elif index == len(ordered_keys):
                    raw["coownership"] = _extract_value(property_value)
            records.append(
                {
                    "Story": raw.get("floor_zone") or _estimate_floor(raw.get("elevation")),
                    "Zone Name": raw.get("zone_name") or "",
                    "Area": raw.get("area_m2") if raw.get("area_m2") is not None else "",
                    "Category": raw.get("zone_category") or "",
                    "區分所有": raw.get("coownership") or "",
                    "Building": _building_from_element_id(raw.get("element_id")),
                }
            )
    return records


def write_csv(records: list[dict[str, Any]]) -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fields = ["Story", "Zone Name", "Area", "Category", "區分所有"]
    with OUTPUT_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            writer.writerow({field: record.get(field, "") for field in fields})


def main() -> int:
    try:
        records = read_records()
    except Exception as exc:
        print(f"Read failed: {exc}", file=sys.stderr)
        return 2

    write_csv(records)
    private_area = sum(_area(row.get("Area")) for row in records if _is_private(row.get("區分所有")))
    common_area = sum(_area(row.get("Area")) for row in records if _is_common(row.get("區分所有")))
    unclassified = [row for row in records if _is_blank(row.get("區分所有"))]
    unclassified_area = sum(_area(row.get("Area")) for row in unclassified)
    by_type = Counter(str(row.get("區分所有") or "---") for row in records)
    by_building: dict[str, dict[str, float]] = defaultdict(lambda: {"private": 0.0, "common": 0.0})
    for row in records:
        building = str(row.get("Building") or "Unknown")
        if _is_private(row.get("區分所有")):
            by_building[building]["private"] += _area(row.get("Area"))
        if _is_common(row.get("區分所有")):
            by_building[building]["common"] += _area(row.get("Area"))

    print(f"csv path: {OUTPUT_PATH}")
    print(f"total zones: {len(records)}")
    print(f"private total area: {private_area:.4f}")
    print(f"common total area: {common_area:.4f}")
    print("building private/common total area:")
    for building in sorted(by_building):
        values = by_building[building]
        print(f"- {building}: private={values['private']:.4f}, common={values['common']:.4f}")
    print(f"unclassified zone count: {len(unclassified)}")
    print(f"unclassified area: {unclassified_area:.4f}")
    print("zone count by 區分所有:")
    for label, count in by_type.most_common():
        print(f"- {label}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
