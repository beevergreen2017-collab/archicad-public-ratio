#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dry-run Zone pretag audit for common-area category planning."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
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

VALID_CATEGORIES = {
    "MAIN_RESIDENTIAL",
    "MAIN_COMMERCIAL",
    "ATTACHED_BALCONY",
    "ATTACHED_OTHER",
    "LC_ENTRY",
    "LC_ENTRY_NON_FAR",
    "LC_LOBBY",
    "LC_HOA",
    "LC_MEP",
    "GC_PARKING_FLOOR",
    "GC_PUBLIC",
    "GC_OTHER",
    "EXCLUDED",
    "UNCLASSIFIED",
}

VALID_CONFIDENCE = {"HIGH", "AMBIGUOUS", "UNCLASSIFIED"}

# Matches the existing server.py connection and property-read approach.
PROP_IDX = {
    "area_m2": 266,
    "zone_name": 278,
    "elevation": 376,
    "floor_zone": 641,
}


@dataclass(frozen=True)
class PretagRule:
    rule_id: str
    priority: int
    match_type: str
    pattern: str
    category: str
    confidence: str
    note: str


@dataclass(frozen=True)
class Classification:
    category: str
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


def _fallback_load_rules(text: str) -> dict[str, Any]:
    rules: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        stripped = line.strip()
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


def load_rules(path: str | os.PathLike[str]) -> list[PretagRule]:
    rules_path = Path(path)
    text = rules_path.read_text(encoding="utf-8-sig")
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
    except ImportError:
        data = _fallback_load_rules(text)
    except Exception as exc:
        raise ValueError(f"YAML parse failed: {exc}") from exc

    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        raise ValueError("Rules file must contain a top-level 'rules' list.")

    rules: list[PretagRule] = []
    for index, item in enumerate(data["rules"], 1):
        if not isinstance(item, dict):
            raise ValueError(f"Rule #{index} must be a mapping.")
        rule_id = str(item.get("id") or f"rule_{index}")
        match_type = str(item.get("match_type", "")).lower()
        category = str(item.get("category", ""))
        confidence = str(item.get("confidence", ""))
        if match_type not in {"regex", "contains", "exact"}:
            raise ValueError(f"{rule_id}: invalid match_type '{match_type}'.")
        if category not in VALID_CATEGORIES:
            raise ValueError(f"{rule_id}: invalid category '{category}'.")
        if confidence not in VALID_CONFIDENCE:
            raise ValueError(f"{rule_id}: invalid confidence '{confidence}'.")
        rules.append(
            PretagRule(
                rule_id=rule_id,
                priority=int(item.get("priority", 9999)),
                match_type=match_type,
                pattern=str(item.get("pattern", "")),
                category=category,
                confidence=confidence,
                note=str(item.get("note", "")),
            )
        )
    return sorted(rules, key=lambda rule: (rule.priority, rule.rule_id))


def _rule_matches(rule: PretagRule, zone_name: str) -> bool:
    if rule.match_type == "exact":
        return zone_name == rule.pattern
    if rule.match_type == "contains":
        return rule.pattern in zone_name
    return re.search(rule.pattern, zone_name) is not None


def classify_zone_name(zone_name: str, rules: Iterable[PretagRule]) -> Classification:
    matches = [rule for rule in rules if _rule_matches(rule, zone_name or "")]
    if not matches:
        return Classification(
            category="UNCLASSIFIED",
            confidence="UNCLASSIFIED",
            matched_rule="",
            multi_match=False,
            other_matches="",
            note="No rule matched.",
        )

    winner = matches[0]
    other_matches = [rule.rule_id for rule in matches[1:]]
    return Classification(
        category=winner.category,
        confidence=winner.confidence,
        matched_rule=winner.rule_id,
        multi_match=bool(other_matches),
        other_matches=";".join(other_matches),
        note=winner.note,
    )


def _extract_value(property_value_dict: dict[str, Any]) -> Any:
    value_obj = property_value_dict.get("propertyValue", {})
    status = value_obj.get("status", "")
    if status in {"notAvailable", "notEvaluated", "userUndefined"}:
        return None
    value = value_obj.get("value", value_obj.get("displayValue"))
    if isinstance(value, dict):
        return value.get("displayValue", value.get("nonLocalizedValue", str(value)))
    return value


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


def read_zones_from_archicad() -> list[dict[str, Any]]:
    try:
        from archicad import ACConnection  # type: ignore
    except ImportError as exc:
        raise RuntimeError("archicad package is not installed.") from exc

    try:
        conn = ACConnection.connect()
        acc = conn.commands
    except Exception as exc:
        raise RuntimeError(
            "Cannot connect to Archicad. Confirm Archicad is open and the Python Palette/API is available."
        ) from exc

    zones = acc.GetElementsByType("Zone")
    if not zones:
        return []

    all_prop_ids = acc.GetAllPropertyIds()
    ordered_keys = ["area_m2", "zone_name", "elevation", "floor_zone"]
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
            floor_zone = raw.get("floor_zone") or ""
            records.append(
                {
                    "guid": str(element_ids[offset].guid),
                    "zone_name": raw.get("zone_name") or "",
                    "story": floor_zone or _estimate_floor(raw.get("elevation")),
                    "area_m2": raw.get("area_m2"),
                    "read_error": "",
                }
            )
    return records


def write_audit_csv(records: list[dict[str, Any]], rules: list[PretagRule], output_dir: str) -> Path:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    csv_path = output_path / f"pretag_audit_{stamp}.csv"

    fields = [
        "Zone_GUID",
        "Zone_Name",
        "Story",
        "Area_m2",
        "Pretagged_Category",
        "Confidence",
        "Matched_Rule",
        "Multi_Match",
        "Other_Matches",
        "Note",
        "Action",
        "Write_Error",
    ]

    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            classification = classify_zone_name(str(record.get("zone_name", "")), rules)
            writer.writerow(
                {
                    "Zone_GUID": record.get("guid", ""),
                    "Zone_Name": record.get("zone_name", ""),
                    "Story": record.get("story", ""),
                    "Area_m2": record.get("area_m2", ""),
                    "Pretagged_Category": classification.category,
                    "Confidence": classification.confidence,
                    "Matched_Rule": classification.matched_rule,
                    "Multi_Match": str(classification.multi_match),
                    "Other_Matches": classification.other_matches,
                    "Note": classification.note,
                    "Action": "DRY_RUN",
                    "Write_Error": record.get("read_error", ""),
                }
            )
    return csv_path


def summarize(records: list[dict[str, Any]], rules: list[PretagRule]) -> dict[str, int]:
    summary = {"HIGH": 0, "AMBIGUOUS": 0, "UNCLASSIFIED": 0, "Multi_Match": 0}
    for record in records:
        classification = classify_zone_name(str(record.get("zone_name", "")), rules)
        if classification.confidence in summary:
            summary[classification.confidence] += 1
        if classification.multi_match:
            summary["Multi_Match"] += 1
    return summary


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Dry-run common-area Zone pretag audit.")
    parser.add_argument("--rules", required=True, help="Path to pretag_rules.yaml.")
    parser.add_argument("--dry-run", action="store_true", required=True, help="Required; no Archicad writes are performed.")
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
    print(f"HIGH count: {summary['HIGH']}")
    print(f"AMBIGUOUS count: {summary['AMBIGUOUS']}")
    print(f"UNCLASSIFIED count: {summary['UNCLASSIFIED']}")
    print(f"Multi_Match count: {summary['Multi_Match']}")
    print(f"output csv path: {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
