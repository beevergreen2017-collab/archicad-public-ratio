import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bucket_aggregation import aggregate_line_items_to_buckets


def load_sample_line_items():
    return json.loads((ROOT / "fixtures" / "sample_line_items.json").read_text(encoding="utf-8"))


def test_aggregate_line_items_to_all_buckets():
    buckets = aggregate_line_items_to_buckets(load_sample_line_items())

    assert abs(buckets["private_area"] - 39.25) <= 0.001
    assert abs(buckets["limited_common_area"] - 20.0) <= 0.001
    assert abs(buckets["general_common_area"] - 40.0) <= 0.001
    assert abs(buckets["parking_area"] - 100.0) <= 0.001


def test_unknown_bucket_goes_to_review_required_area():
    buckets = aggregate_line_items_to_buckets(load_sample_line_items())

    assert abs(buckets["review_required_area"] - 12.0) <= 0.001


def test_area_can_be_float_convertible_string():
    buckets = aggregate_line_items_to_buckets(
        [
            {
                "line_item": "\u967d\u81fa",
                "bucket": "Private",
                "total_area": "8.5",
            }
        ]
    )

    assert buckets["private_area"] == 8.5
