#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run public-ratio domain pipeline from ZoneRecord JSON."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from area_extraction import extract_area_buckets
from public_ratio import compute_public_ratio


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run public-ratio domain pipeline from ZoneRecord JSON.")
    parser.add_argument("zone_records_json", help="Path to ZoneRecord JSON exported from Archicad.")
    parser.add_argument(
        "--resident-share",
        type=float,
        required=True,
        help="Project-specific resident registration share. Must come from verified project data.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    zone_records = json.loads(Path(args.zone_records_json).read_text(encoding="utf-8"))
    buckets = extract_area_buckets(zone_records)
    ratio = compute_public_ratio(
        private_area=buckets["private_area"],
        limited_common_area=buckets["limited_common_area"],
        general_common_gross=buckets["general_common_area"],
        resident_share=args.resident_share,
    )

    report = {
        "zone_records_path": args.zone_records_json,
        "resident_share": args.resident_share,
        "buckets": buckets,
        "public_ratio": ratio,
    }

    output_dir = Path("reports")
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    output_path = output_dir / f"public_ratio_report_{stamp}.json"
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"private_area: {buckets['private_area']}")
    print(f"limited_common_area: {buckets['limited_common_area']}")
    print(f"general_common_area: {buckets['general_common_area']}")
    print(f"parking_area: {buckets['parking_area']}")
    print(f"review_required_area: {buckets['review_required_area']}")
    print(f"public_ratio_registered_percent: {ratio['public_ratio_registered_percent']}")
    print(f"public_ratio_vs_private_percent: {ratio['public_ratio_vs_private_percent']}")
    print(f"review_items count: {len(buckets['review_items'])}")
    print(f"report path: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
