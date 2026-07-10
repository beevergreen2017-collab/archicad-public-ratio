"""Create runtime LineItem dictionaries from registry metadata."""

from __future__ import annotations

from typing import Any

from registry_loader import get_bucket_by_id, get_line_item_by_id, load_bucket_registry, load_line_item_registry


BUCKET_ID_TO_RUNTIME_NAME = {
    "PRIVATE": "Private",
    "LIMITED_COMMON": "Limited Common",
    "GENERAL_COMMON": "General Common",
    "PARKING": "Parking",
    "REVIEW_REQUIRED": "Review Required",
}


def _load_registries(registries: dict[str, list[dict[str, Any]]] | None) -> dict[str, list[dict[str, Any]]]:
    if registries is not None:
        return registries
    return {
        "buckets": load_bucket_registry(),
        "line_items": load_line_item_registry(),
    }


def make_line_item_from_registry(
    line_item_id: str,
    total_area,
    registries: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Create a runtime LineItem dictionary from a canonical line item id."""

    loaded = _load_registries(registries)
    buckets = loaded.get("buckets", [])
    line_items = loaded.get("line_items", [])

    line_item = get_line_item_by_id(line_items, line_item_id)
    if line_item is None:
        raise ValueError(f"Unknown public-ratio line item id: {line_item_id}")

    bucket_id = line_item.get("bucket")
    bucket = get_bucket_by_id(buckets, bucket_id)
    if bucket is None:
        raise ValueError(f"Line item {line_item_id} references unknown bucket: {bucket_id}")

    runtime_bucket = BUCKET_ID_TO_RUNTIME_NAME.get(bucket_id)
    if runtime_bucket is None:
        raise ValueError(f"Bucket {bucket_id} has no runtime bucket name mapping.")

    return {
        "line_item": line_item["display_name_zh"],
        "bucket": runtime_bucket,
        "total_area": float(total_area),
        "line_item_id": line_item_id,
        "bucket_id": bucket_id,
    }
