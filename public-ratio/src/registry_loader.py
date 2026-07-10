"""Load and validate Public Ratio registry metadata."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


PUBLIC_RATIO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUCKET_REGISTRY = PUBLIC_RATIO_ROOT / "registry" / "public_ratio_buckets.yaml"
DEFAULT_LINE_ITEM_REGISTRY = PUBLIC_RATIO_ROOT / "registry" / "public_ratio_line_items.yaml"
DEFAULT_RESIDENT_SHARE_REGISTRY = PUBLIC_RATIO_ROOT / "registry" / "public_ratio_resident_shares.yaml"
UNSUPPORTED_ESTIMATE_BASIS_MESSAGE = "estimate basis not supported; restore from git history if needed"


def _load_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Registry YAML must contain a mapping: {path}")
    return data


def _validate_unique_ids(items: list[dict[str, Any]], *, label: str) -> None:
    seen: set[str] = set()
    duplicates: set[str] = set()

    for item in items:
        item_id = item.get("id")
        if not item_id:
            raise ValueError(f"{label} registry item is missing id.")
        if item_id in seen:
            duplicates.add(str(item_id))
        seen.add(str(item_id))

    if duplicates:
        duplicate_list = ", ".join(sorted(duplicates))
        raise ValueError(f"Duplicate {label} registry id(s): {duplicate_list}")


def load_bucket_registry(path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load bucket registry entries."""

    registry_path = Path(path) if path is not None else DEFAULT_BUCKET_REGISTRY
    data = _load_yaml(registry_path)
    buckets = data.get("buckets")
    if not isinstance(buckets, list):
        raise ValueError(f"Bucket registry must contain a buckets list: {registry_path}")

    _validate_unique_ids(buckets, label="bucket")
    return buckets


def load_line_item_registry(path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load line item registry entries and validate bucket references."""

    registry_path = Path(path) if path is not None else DEFAULT_LINE_ITEM_REGISTRY
    data = _load_yaml(registry_path)
    line_items = data.get("line_items")
    if not isinstance(line_items, list):
        raise ValueError(f"Line item registry must contain a line_items list: {registry_path}")

    _validate_unique_ids(line_items, label="line item")
    bucket_ids = {bucket["id"] for bucket in load_bucket_registry()}
    for item in line_items:
        bucket_id = item.get("bucket")
        if bucket_id not in bucket_ids:
            item_id = item.get("id", "<missing id>")
            raise ValueError(f"Line item {item_id} references unknown bucket: {bucket_id}")

    return line_items


def load_resident_share_registry(path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load resident-share registry entries."""

    registry_path = Path(path) if path is not None else DEFAULT_RESIDENT_SHARE_REGISTRY
    data = _load_yaml(registry_path)
    entries = data.get("resident_shares")
    if not isinstance(entries, list):
        raise ValueError(f"Resident-share registry must contain a resident_shares list: {registry_path}")

    _validate_unique_ids([{"id": entry.get("case_id")} for entry in entries], label="resident share")
    for entry in entries:
        _validate_resident_share_entry(entry)
    return entries


def _validate_resident_share_entry(entry: dict[str, Any]) -> None:
    case_id = entry.get("case_id", "<missing case_id>")
    basis = entry.get("basis")
    confidence = entry.get("confidence")

    if basis != "registered":
        raise ValueError(UNSUPPORTED_ESTIMATE_BASIS_MESSAGE)
    if confidence not in {"high"}:
        raise ValueError(f"Resident-share entry {case_id} has unsupported confidence: {confidence}")
    if not entry.get("source_doc"):
        raise ValueError(f"Resident-share entry {case_id} is missing source_doc.")
    if not entry.get("as_of_date"):
        raise ValueError(f"Resident-share entry {case_id} is missing as_of_date.")

    if basis == "registered":
        required = ["resident_numerator", "parking_numerator", "denominator"]
        missing = [field for field in required if entry.get(field) in (None, "")]
        if missing:
            raise ValueError(f"Registered resident-share entry {case_id} is missing {', '.join(missing)}.")

        resident_numerator = int(entry["resident_numerator"])
        parking_numerator = int(entry["parking_numerator"])
        denominator = int(entry["denominator"])
        if denominator <= 0:
            raise ValueError(f"Resident-share entry {case_id} denominator must be greater than zero.")
        if resident_numerator < 0 or parking_numerator < 0:
            raise ValueError(f"Resident-share entry {case_id} numerators must be non-negative.")
        if resident_numerator + parking_numerator != denominator:
            raise ValueError(
                f"Resident-share entry {case_id} numerators must sum to denominator."
            )

        resident_share = resident_numerator / denominator
        parking_share = parking_numerator / denominator
        entry["resident_share"] = resident_share
        entry["parking_share"] = parking_share
        entry["derivation"] = {
            "resident_numerator": resident_numerator,
            "parking_numerator": parking_numerator,
            "denominator": denominator,
            "source_doc": entry["source_doc"],
        }


def get_line_item_by_id(line_items: list[dict[str, Any]], line_item_id: str) -> dict[str, Any] | None:
    """Return a line item by id, or None if not found."""

    return next((item for item in line_items if item.get("id") == line_item_id), None)


def get_bucket_by_id(buckets: list[dict[str, Any]], bucket_id: str) -> dict[str, Any] | None:
    """Return a bucket by id, or None if not found."""

    return next((bucket for bucket in buckets if bucket.get("id") == bucket_id), None)


def get_resident_share_by_case_id(entries: list[dict[str, Any]], case_id: str) -> dict[str, Any] | None:
    """Return a resident-share entry by case id, or None if not found."""

    return next((entry for entry in entries if entry.get("case_id") == case_id), None)
