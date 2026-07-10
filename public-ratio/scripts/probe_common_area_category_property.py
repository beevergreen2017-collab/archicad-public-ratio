#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only schema probe for Common_Area_Category / public-area category."""

from __future__ import annotations

import json
import sys
from typing import Any


TARGET_INTERNAL_NAME = "Common_Area_Category"
TARGET_DISPLAY_NAME = "公設分類"
TARGET_GROUP_NAME = "Kuma_AI_Office"


def to_dict(value: Any) -> dict[str, Any]:
    if hasattr(value, "to_dict"):
        try:
            converted = value.to_dict()
            return converted if isinstance(converted, dict) else {"value": converted}
        except Exception:
            pass
    if isinstance(value, dict):
        return value
    return {"repr": repr(value), "type": type(value).__name__}


def compact(value: Any) -> Any:
    if hasattr(value, "to_dict"):
        return compact(value.to_dict())
    if isinstance(value, dict):
        return {str(k): compact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [compact(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return repr(value)


def find_key_recursive(data: Any, wanted_fragments: tuple[str, ...]) -> list[Any]:
    found: list[Any] = []
    if isinstance(data, dict):
        for key, value in data.items():
            lowered = str(key).lower()
            if any(fragment in lowered for fragment in wanted_fragments):
                found.append(value)
            found.extend(find_key_recursive(value, wanted_fragments))
    elif isinstance(data, list):
        for item in data:
            found.extend(find_key_recursive(item, wanted_fragments))
    return found


def extract_definition(raw_definition: Any) -> dict[str, Any]:
    data = to_dict(raw_definition)
    definition = data.get("propertyDefinition", data)
    group = definition.get("group", {}) if isinstance(definition, dict) else {}
    if not isinstance(group, dict):
        group = to_dict(group)
    return {
        "raw": compact(data),
        "definition": definition if isinstance(definition, dict) else data,
        "group_name": group.get("name") or group.get("localizedName") or "",
        "property_name": definition.get("name", "") if isinstance(definition, dict) else "",
        "description": definition.get("description", "") if isinstance(definition, dict) else "",
    }


def is_target_property(info: dict[str, Any]) -> bool:
    group_name = str(info.get("group_name", ""))
    property_name = str(info.get("property_name", ""))
    raw_text = json.dumps(info.get("raw", {}), ensure_ascii=False)
    name_match = (
        property_name == TARGET_INTERNAL_NAME
        or property_name == TARGET_DISPLAY_NAME
        or TARGET_INTERNAL_NAME in raw_text
        or TARGET_DISPLAY_NAME in raw_text
    )
    group_match = not group_name or group_name == TARGET_GROUP_NAME or TARGET_GROUP_NAME in raw_text
    return name_match and group_match


def describe_property_id(prop_id: Any) -> dict[str, Any]:
    data = to_dict(prop_id)
    text = json.dumps(compact(data), ensure_ascii=False)
    nested_property_id = data.get("propertyId")
    nested_guid = nested_property_id.get("guid") if isinstance(nested_property_id, dict) else ""
    return {
        "raw": compact(data),
        "guid": data.get("guid") or data.get("propertyGuid") or nested_guid,
        "identifier": data.get("identifier") or data.get("name") or text,
    }


def get_all_property_ids(acc: Any) -> list[Any]:
    try:
        return list(acc.GetAllPropertyIds())
    except Exception:
        pass

    prop_ids: list[Any] = []
    groups = acc.GetAllPropertyGroupIds()
    for group in groups:
        try:
            prop_ids.extend(acc.GetAllPropertyIdsOfGroup(group))
        except Exception:
            continue
    return prop_ids


def probe_zone_availability(acc: Any, property_id: Any) -> dict[str, Any]:
    try:
        zones = acc.GetElementsByType("Zone")
    except Exception as exc:
        return {"can_check": False, "available": None, "reason": f"Cannot read Zone elements: {exc}"}
    if not zones:
        return {"can_check": True, "available": None, "reason": "No Zone elements found."}

    first_zone_id = zones[0].elementId
    try:
        available_sets = acc.GetPropertyIdsOfElements([first_zone_id])
    except Exception as exc:
        try:
            available_sets = acc.GetAllPropertyIdsOfElements([first_zone_id])
        except Exception as fallback_exc:
            return {
                "can_check": False,
                "available": None,
                "reason": f"Property availability API failed: {exc}; fallback failed: {fallback_exc}",
            }

    target_text = json.dumps(compact(to_dict(property_id)), ensure_ascii=False)
    available_text = json.dumps(compact(available_sets), ensure_ascii=False)
    return {
        "can_check": True,
        "available": target_text in available_text,
        "sample_zone_guid": str(first_zone_id.guid),
    }


def main() -> int:
    try:
        from archicad import ACConnection  # type: ignore
    except ImportError:
        print("archicad package is not installed.", file=sys.stderr)
        return 2

    try:
        conn = ACConnection.connect()
        acc = conn.commands
    except Exception as exc:
        print(
            "Cannot connect to Archicad. Open an Archicad project and confirm the Python API/Add-on is available.",
            file=sys.stderr,
        )
        print(f"Connection error: {exc}", file=sys.stderr)
        return 2

    try:
        property_ids = get_all_property_ids(acc)
        definitions = acc.GetDetailsOfProperties(property_ids)
    except Exception as exc:
        print(f"Cannot read property definitions: {exc}", file=sys.stderr)
        return 3

    matches: list[tuple[Any, dict[str, Any]]] = []
    for prop_id, raw_definition in zip(property_ids, definitions):
        info = extract_definition(raw_definition)
        if is_target_property(info):
            matches.append((prop_id, info))

    if not matches:
        print("Property not found.")
        print(
            "Please create Common_Area_Category / 公設分類 in Archicad Property Manager, group Kuma_AI_Office."
        )
        print(f"Scanned property definitions: {len(definitions)}")
        return 1

    print(f"Found matching properties: {len(matches)}")
    for index, (prop_id, info) in enumerate(matches, 1):
        raw_definition = info["raw"]
        option_candidates = find_key_recursive(raw_definition, ("option", "enum", "choice", "possible", "value"))
        type_candidates = find_key_recursive(raw_definition, ("type", "value"))
        zone_availability = probe_zone_availability(acc, prop_id)
        output = {
            "match_index": index,
            "property_id": describe_property_id(prop_id),
            "group_name": info.get("group_name", ""),
            "property_name": info.get("property_name", ""),
            "description": info.get("description", ""),
            "type_candidates": compact(type_candidates[:20]),
            "possibly_option_set_or_choice": bool(
                json.dumps(raw_definition, ensure_ascii=False).lower().find("option") >= 0
                or json.dumps(raw_definition, ensure_ascii=False).lower().find("enum") >= 0
                or json.dumps(raw_definition, ensure_ascii=False).lower().find("choice") >= 0
            ),
            "options_or_enum_candidates": compact(option_candidates[:20]),
            "zone_availability": zone_availability,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
