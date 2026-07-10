import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from domain_pipeline import run_public_ratio_domain_pipeline


def sample_zone_records():
    return [
        {
            "guid": "private",
            "element_id": "Z-1",
            "zone_name": "住宅",
            "story": "2F",
            "area": 100.0,
            "category": "H-2",
            "coownership": "專有部分",
        },
        {
            "guid": "limited",
            "element_id": "Z-2",
            "zone_name": "共同出入空間",
            "story": "2F",
            "area": 20.0,
            "category": "",
            "coownership": "一部共有大公",
        },
        {
            "guid": "general",
            "element_id": "Z-3",
            "zone_name": "公共使用空間",
            "story": "1F",
            "area": 30.0,
            "category": "",
            "coownership": "社區大公",
        },
        {
            "guid": "parking",
            "element_id": "Z-4",
            "zone_name": "停車空間",
            "story": "B1",
            "area": 40.0,
            "category": "O-5",
            "coownership": "車公",
        },
    ]


def assert_area(actual, expected):
    assert abs(actual - expected) <= 0.01


def test_domain_pipeline_returns_registered_share_outputs():
    result = run_public_ratio_domain_pipeline(
        sample_zone_records(),
        resident_share=0.5,
    )

    buckets = result["buckets"]

    assert_area(buckets["private_area"], 100.0)
    assert_area(buckets["limited_common_area"], 20.0)
    assert_area(buckets["general_common_area"], 30.0)
    assert_area(buckets["parking_area"], 40.0)
    assert buckets["review_required_area"] == 0.0
    assert "public_ratio_registered" in result["public_ratio"]
    assert "public_ratio_vs_private" in result["public_ratio"]
    assert_area(result["public_ratio"]["general_common_resident_area"], 15.0)


def test_domain_pipeline_returns_intermediate_layers():
    result = run_public_ratio_domain_pipeline(
        sample_zone_records(),
        resident_share=0.5,
    )

    assert len(result["grouped_rows"]) == 4
    assert len(result["line_items"]) == 4
    assert set(result) == {"grouped_rows", "line_items", "buckets", "public_ratio"}
