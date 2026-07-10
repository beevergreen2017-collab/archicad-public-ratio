#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only Archicad ZoneRecord exporter."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any


TARGET_PROPERTY_NAME = "區分所有"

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


def find_property_id(acc: Any, property_name: str) -> Any:
    property_ids = list(acc.GetAllPropertyIds())
    definitions = acc.GetDetailsOfProperties(property_ids)
    for prop_id, definition in zip(property_ids, definitions):
        if _extract_property_name(definition) == property_name:
            return prop_id
        if property_name in json.dumps(_to_dict(definition), ensure_ascii=False):
            return prop_id
    raise LookupError(f"Property not found: {property_name}")


def export_zone_records() -> list[dict[str, Any]]:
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
        element_ids = [zone.elementId for zone in batch]
        wrappers = acc.GetPropertyValuesOfElements(element_ids, prop_ids)
        for offset, wrapper in enumerate(wrappers):
            raw: dict[str, Any] = {}
            values = wrapper.to_dict().get("propertyValues", [])
            for index, property_value in enumerate(values):
                if index < len(ordered_keys):
                    raw[ordered_keys[index]] = _extract_value(property_value)
                elif index == len(ordered_keys):
                    raw["coownership"] = _extract_value(property_value)
            records.append(
                {
                    "guid": str(element_ids[offset].guid),
                    "element_id": raw.get("element_id") or "",
                    "zone_name": raw.get("zone_name") or "",
                    "story": raw.get("floor_zone") or _estimate_floor(raw.get("elevation")),
                    "area": raw.get("area_m2"),
                    "category": raw.get("zone_category") or "",
                    "coownership": raw.get("coownership") or "",
                }
            )
    return records


def main() -> int:
    try:
        records = export_zone_records()
    except Exception as exc:
        print(f"Export failed: {exc}", file=sys.stderr)
        return 2

    output_dir = Path("reports")
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    output_path = output_dir / f"zone_records_{stamp}.json"
    output_path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"zone count: {len(records)}")
    print(f"json path: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
