"""Pure public-ratio domain pipeline.

This module wires the domain layers together. It has no Archicad, MCP, GUI,
CSV, or property-write dependencies.
"""

from __future__ import annotations

from typing import Any

from bucket_aggregation import aggregate_line_items_to_buckets
from grouped_report import group_zone_records
from line_item_mapping import map_grouped_rows_to_line_items
from public_ratio import compute_public_ratio


def run_public_ratio_domain_pipeline(
    zone_records: list[dict[str, Any]],
    resident_share,
    resident_share_entry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run ZoneRecord input through the pure public-ratio domain pipeline."""

    grouped_rows = group_zone_records(zone_records)
    line_items = map_grouped_rows_to_line_items(grouped_rows)
    buckets = aggregate_line_items_to_buckets(line_items)
    public_ratio = compute_public_ratio(
        private_area=buckets["private_area"],
        limited_common_area=buckets["limited_common_area"],
        general_common_gross=buckets["general_common_area"],
        resident_share=resident_share,
    )

    result = {
        "grouped_rows": grouped_rows,
        "line_items": line_items,
        "buckets": buckets,
        "public_ratio": public_ratio,
    }
    if resident_share_entry is not None:
        result["resident_share_entry"] = resident_share_entry
    return result
