#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only audit for existing Archicad Zone property: 區分所有."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


EXIT_ARCHICAD_CONNECT = 2
EXIT_NO_ZONES = 3
EXIT_YAML_LOAD = 4
EXIT_CSV_WRITE = 5
EXIT_PROPERTY_NOT_FOUND = 6

TARGET_PROPERTY_NAME = "區分所有"
BLANK_VALUES = {"", "---", "None", "null"}
VALID_CONFIDENCE = {"HIGH", "AMBIGUOUS", "UNCLASSIFIED"}

PROP_IDX = {
    "area_m2": 266,
    "zone_name": 278,
    "elevation": 376,
    "floor_zone": 641,
}


@dataclass(frozen=True)
class CoownershipRule:
    rule_id: str
    priority: int
    match_type: str
    pattern: str
    suggested: str
    confidence: str
    note: str


@dataclass(frozen=True)
class Suggestion:
    suggested: str
    confidence: str
    matched_rule: str
    multi_match: bool
    other_matches: str
    note: str


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if not value:
        return ""
    if value[0:1] in {"'", '"'} and value[-1:] == value[0]:
        return value[1:-1]
    if value.isdigit() or (value.startswith("-") and value[1:].isdigit()):
        return int(value)
    return value


def _fallback_load_yaml(text: str) -> dict[str, Any]:
    rules: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped == "rules:":
            continue
        if stripped.startswith("- "):
            if current:
                rules.append(current)
            current = {}
            rest = stripped[2:].strip()
            if rest:
                key, sep, value = rest.partition(":")
                if not sep:
                    raise ValueError(f"Invalid rule line: {raw_line}")
                current[key.strip()] = _parse_scalar(value)
            continue
        if current is None:
            raise ValueError(f"Unexpected YAML line: {raw_line}")
        key, sep, value = stripped.partition(":")
        if not sep:
            raise ValueError(f"Invalid YAML line: {raw_line}")
        current[key.strip()] = _parse_scalar(value)
    if current:
        rules.append(current)
    return {"rules": rules}


def load_rules(path: str | os.PathLike[str]) -> list[CoownershipRule]:
    text = Path(path).read_text(encoding="utf-8-sig")
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
    except ImportError:
        data = _fallback_load_yaml(text)
    except Exception as exc:
        raise ValueError(f"YAML parse failed: {exc}") from exc

    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        raise ValueError("Rules file must contain a top-level 'rules' list.")

    rules: list[CoownershipRule] = []
    for index, item in enumerate(data["rules"], 1):
        if not isinstance(item, dict):
            raise ValueError(f"Rule #{index} must be a mapping.")
        rule_id = str(item.get("id") or f"rule_{index}")
        match_type = str(item.get("match_type", "")).lower()
        confidence = str(item.get("confidence", ""))
        if match_type not in {"regex", "contains", "exact"}:
            raise ValueError(f"{rule_id}: invalid match_type '{match_type}'.")
        if confidence not in VALID_CONFIDENCE:
            raise ValueError(f"{rule_id}: invalid confidence '{confidence}'.")
        rules.append(
            CoownershipRule(
                rule_id=rule_id,
                priority=int(item.get("priority", 9999)),
                match_type=match_type,
                pattern=str(item.get("pattern", "")),
                suggested=str(item.get("suggested", "")),
                confidence=confidence,
                note=str(item.get("note", "")),
            )
        )
    return sorted(rules, key=lambda rule: (rule.priority, rule.rule_id))


def _rule_matches(rule: CoownershipRule, zone_name: str) -> bool:
    if rule.match_type == "exact":
        return zone_name == rule.pattern
    if rule.match_type == "contains":
        return rule.pattern in zone_name
    return re.search(rule.pattern, zone_name) is not None


def suggest_for_zone_name(zone_name: str, rules: Iterable[CoownershipRule]) -> Suggestion:
    matches = [rule for rule in rules if _rule_matches(rule, zone_name or "")]
    if not matches:
        return Suggestion("", "UNCLASSIFIED", "", False, "", "No rule matched.")
    winner = matches[0]
    other_matches = [rule.rule_id for rule in matches[1:]]
    return Suggestion(
        winner.suggested,
        winner.confidence,
        winner.rule_id,
        bool(other_matches),
        ";".join(other_matches),
        winner.note,
    )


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


def _is_blank(value: Any) -> bool:
    return value is None or str(value).strip() in BLANK_VALUES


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


def _extract_property_name(raw_definition: Any) -> str:
    data = _to_dict(raw_definition)
    definition = data.get("propertyDefinition", data)
    return str(definition.get("name", "")) if isinstance(definition, dict) else ""


def find_property_id(acc: Any, property_name: str) -> Any:
    property_ids = list(acc.GetAllPropertyIds())
    definitions = acc.GetDetailsOfProperties(property_ids)
    for prop_id, definition in zip(property_ids, definitions):
        if _extract_property_name(definition) == property_name:
            return prop_id
        if property_name in json.dumps(_to_dict(definition), ensure_ascii=False):
            return prop_id
    raise LookupError(f"Property not found: {property_name}")


def read_zones_from_archicad() -> list[dict[str, Any]]:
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

    coownership_pid = find_property_id(acc, TARGET_PROPERTY_NAME)
    zones = acc.GetElementsByType("Zone")
    if not zones:
        return []

    all_prop_ids = acc.GetAllPropertyIds()
    ordered_keys = ["area_m2", "zone_name", "elevation", "floor_zone"]
    prop_ids = [all_prop_ids[PROP_IDX[key]] for key in ordered_keys if PROP_IDX[key] < len(all_prop_ids)]
    prop_ids.append(coownership_pid)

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
                elif index == len(ordered_keys):
                    raw["coownership"] = _extract_value(property_value)
            floor_zone = raw.get("floor_zone") or ""
            records.append(
                {
                    "guid": str(element_ids[offset].guid),
                    "zone_name": raw.get("zone_name") or "",
                    "story": floor_zone or _estimate_floor(raw.get("elevation")),
                    "area_m2": raw.get("area_m2"),
                    "coownership": raw.get("coownership"),
                }
            )
    return records


def write_audit_csv(records: list[dict[str, Any]], rules: list[CoownershipRule], output_dir: str) -> Path:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    csv_path = output_path / f"coownership_audit_{stamp}.csv"
    fields = [
        "Zone_GUID",
        "Zone_Name",
        "Story",
        "Area_m2",
        "Current_區分所有",
        "Suggested_區分所有",
        "Confidence",
        "Matched_Rule",
        "Multi_Match",
        "Other_Matches",
        "Review_Required",
        "Note",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            current = record.get("coownership")
            blank_current = _is_blank(current)
            suggestion = suggest_for_zone_name(str(record.get("zone_name", "")), rules) if blank_current else None
            review_required = bool(
                blank_current
                and (
                    suggestion is None
                    or suggestion.confidence != "HIGH"
                    or suggestion.multi_match
                    or not suggestion.suggested
                )
            )
            writer.writerow(
                {
                    "Zone_GUID": record.get("guid", ""),
                    "Zone_Name": record.get("zone_name", ""),
                    "Story": record.get("story", ""),
                    "Area_m2": record.get("area_m2", ""),
                    "Current_區分所有": "" if current is None else current,
                    "Suggested_區分所有": suggestion.suggested if suggestion else "",
                    "Confidence": suggestion.confidence if suggestion else "",
                    "Matched_Rule": suggestion.matched_rule if suggestion else "",
                    "Multi_Match": str(suggestion.multi_match) if suggestion else "False",
                    "Other_Matches": suggestion.other_matches if suggestion else "",
                    "Review_Required": str(review_required),
                    "Note": suggestion.note if suggestion else "Already classified; no suggestion generated.",
                }
            )
    return csv_path


def summarize(records: list[dict[str, Any]], rules: list[CoownershipRule]) -> dict[str, int]:
    summary = {"already_classified": 0, "unclassified": 0, "suggested": 0, "ambiguous": 0, "multi_match": 0}
    for record in records:
        if not _is_blank(record.get("coownership")):
            summary["already_classified"] += 1
            continue
        summary["unclassified"] += 1
        suggestion = suggest_for_zone_name(str(record.get("zone_name", "")), rules)
        if suggestion.suggested:
            summary["suggested"] += 1
        if suggestion.confidence == "AMBIGUOUS":
            summary["ambiguous"] += 1
        if suggestion.multi_match:
            summary["multi_match"] += 1
    return summary


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only 區分所有 Zone audit.")
    parser.add_argument("--rules", default="rules/coownership_pretag_rules.yaml", help="Path to rules YAML.")
    parser.add_argument("--output-dir", default="reports", help="Directory for audit CSV output.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    try:
        rules = load_rules(args.rules)
    except Exception as exc:
        print(f"YAML load failed: {exc}", file=sys.stderr)
        return EXIT_YAML_LOAD
    try:
        records = read_zones_from_archicad()
    except LookupError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_PROPERTY_NOT_FOUND
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_ARCHICAD_CONNECT
    if not records:
        print("No Zone elements found in the current Archicad project.", file=sys.stderr)
        return EXIT_NO_ZONES
    try:
        csv_path = write_audit_csv(records, rules, args.output_dir)
    except Exception as exc:
        print(f"CSV write failed: {exc}", file=sys.stderr)
        return EXIT_CSV_WRITE
    summary = summarize(records, rules)
    print(f"total zones: {len(records)}")
    print(f"already classified count: {summary['already_classified']}")
    print(f"unclassified count: {summary['unclassified']}")
    print(f"suggested count: {summary['suggested']}")
    print(f"ambiguous count: {summary['ambiguous']}")
    print(f"multi_match count: {summary['multi_match']}")
    print(f"csv path: {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
