#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only Zone inventory data-quality audit."""

from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path
from typing import Any


OUTPUT_PATH = Path("reports/zone_inventory_audit.csv")

PROP_IDX = {
    "area_m2": 266,
    "zone_name": 278,
    "zone_number": 279,
    "zone_category": 280,
    "elevation": 376,
    "floor_zone": 641,
}


def _extract_value(property_value_dict: dict[str, Any]) -> Any:
    value_obj = property_value_dict.get("propertyValue", {})
    status = value_obj.get("status", "")
    if status in {"notAvailable", "notEvaluated", "userUndefined"}:
        return None
    value = value_obj.get("value", value_obj.get("displayValue"))
    if isinstance(value, dict):
        return value.get("displayValue", value.get("nonLocalizedValue", str(value)))
    return value


def _has_value(value: Any) -> bool:
    return value is not None and str(value).strip() not in {"", "---"}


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


def read_zone_inventory() -> list[dict[str, Any]]:
    try:
        from archicad import ACConnection  # type: ignore
    except ImportError as exc:
        raise RuntimeError("archicad package is not installed.") from exc

    try:
        conn = ACConnection.connect()
        if conn is None:
            raise RuntimeError("ACConnection.connect() returned None.")
        acc = conn.commands
    except Exception as exc:
        raise RuntimeError(
            "Cannot connect to Archicad. Confirm Archicad is open and the Python API is available."
        ) from exc

    zones = acc.GetElementsByType("Zone")
    if not zones:
        return []

    all_prop_ids = acc.GetAllPropertyIds()
    ordered_keys = ["area_m2", "zone_name", "zone_number", "zone_category", "elevation", "floor_zone"]
    prop_ids = [all_prop_ids[PROP_IDX[key]] for key in ordered_keys if PROP_IDX[key] < len(all_prop_ids)]
    records: list[dict[str, Any]] = []
    batch_size = 100
    for start in range(0, len(zones), batch_size):
        batch = zones[start : start + batch_size]
        element_ids = [zone.elementId for zone in batch]
        values_wrappers = acc.GetPropertyValuesOfElements(element_ids, prop_ids)
        for offset, wrapper in enumerate(values_wrappers):
            raw: dict[str, Any] = {}
            property_values = wrapper.to_dict().get("propertyValues", [])
            for index, property_value in enumerate(property_values):
                if index < len(ordered_keys):
                    raw[ordered_keys[index]] = _extract_value(property_value)
            records.append(
                {
                    "GUID": str(element_ids[offset].guid),
                    "Zone Number": raw.get("zone_number") or "",
                    "Zone Name": raw.get("zone_name") or "",
                    "Story": raw.get("floor_zone") or _estimate_floor(raw.get("elevation")),
                    "Area": raw.get("area_m2") if raw.get("area_m2") is not None else "",
                    "Category": raw.get("zone_category") or "",
                }
            )
    return records


def write_csv(records: list[dict[str, Any]]) -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "GUID",
        "Zone Number",
        "Zone Name",
        "Story",
        "Area",
        "Category",
        "Has_Name",
        "Has_Number",
        "Has_Category",
    ]
    with OUTPUT_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            row = dict(record)
            row["Has_Name"] = str(_has_value(record.get("Zone Name")))
            row["Has_Number"] = str(_has_value(record.get("Zone Number")))
            row["Has_Category"] = str(_has_value(record.get("Category")))
            writer.writerow(row)


def print_counter(title: str, counter: Counter[str], limit: int) -> None:
    print(title)
    for value, count in counter.most_common(limit):
        label = value if value else "<EMPTY>"
        print(f"- {label}: {count}")


def main() -> int:
    try:
        records = read_zone_inventory()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if not records:
        print("No Zone elements found in the current Archicad project.", file=sys.stderr)
        return 3

    write_csv(records)
    empty_names = [row for row in records if not _has_value(row.get("Zone Name"))]
    empty_numbers = [row for row in records if not _has_value(row.get("Zone Number"))]
    empty_categories = [row for row in records if not _has_value(row.get("Category"))]
    name_counter = Counter(str(row.get("Zone Name") or "") for row in records)
    category_counter = Counter(str(row.get("Category") or "") for row in records)
    largest_unnamed = sorted(
        empty_names,
        key=lambda row: row.get("Area") if isinstance(row.get("Area"), (int, float)) else -1,
        reverse=True,
    )[:20]

    print(f"total zones: {len(records)}")
    print(f"empty Zone Name count: {len(empty_names)}")
    print(f"empty Zone Number count: {len(empty_numbers)}")
    print(f"empty Category count: {len(empty_categories)}")
    print(f"csv path: {OUTPUT_PATH}")
    print_counter("top 50 most common Zone Names:", name_counter, 50)
    print_counter("top 50 most common Categories:", category_counter, 50)
    print("largest 20 unnamed Zones:")
    for row in largest_unnamed:
        print(
            f"- GUID={row['GUID']} | Story={row['Story']} | Area={row['Area']} | "
            f"Zone Number={row['Zone Number']} | Category={row['Category']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
