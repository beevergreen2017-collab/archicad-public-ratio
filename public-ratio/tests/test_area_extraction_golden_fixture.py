import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from area_extraction import extract_area_buckets


def test_parking_overrides_coownership_common():
    records = [
        {
            "guid": "parking-override",
            "element_id": "PK-1",
            "zone_name": "停車空間",
            "story": "B1",
            "area": 100.0,
            "category": "O-5",
            "coownership": "共用部分：全部共有",
        }
    ]

    result = extract_area_buckets(records)

    assert result["parking_area"] == 100.0
    assert result["general_common_area"] == 0.0


def test_unknown_zone_goes_to_review_required():
    records = [
        {
            "guid": "unknown-zone",
            "element_id": "U-1",
            "zone_name": "未定義空間",
            "story": "R1",
            "area": 12.5,
            "category": "UNKNOWN",
            "coownership": "---",
        }
    ]

    result = extract_area_buckets(records)

    assert result["review_required_area"] == 12.5
    assert len(result["review_items"]) == 1
    assert result["review_items"][0]["guid"] == "unknown-zone"
    assert result["review_items"][0]["reason"] == "unresolved_area_bucket"
    assert result["review_items"][0]["suggested_bucket"] == "Review Required"


def test_case_343_community_general_common_maps_to_general_common():
    records = [
        {
            "guid": "community-general",
            "element_id": "G-1",
            "zone_name": "",
            "story": "1F",
            "area": 77.0,
            "category": "",
            "coownership": "社區大公",
        }
    ]

    result = extract_area_buckets(records)

    assert result["general_common_area"] == 77.0
    assert result["review_required_area"] == 0.0


def test_case_343_partial_common_big_or_small_common_maps_to_limited_common():
    records = [
        {
            "guid": "limited-big",
            "element_id": "L-1",
            "zone_name": "",
            "story": "2F",
            "area": 30.0,
            "category": "",
            "coownership": "一部共有大公",
        },
        {
            "guid": "limited-small",
            "element_id": "L-2",
            "zone_name": "",
            "story": "3F",
            "area": 12.5,
            "category": "",
            "coownership": "一部共有小公",
        },
    ]

    result = extract_area_buckets(records)

    assert result["limited_common_area"] == 42.5
    assert result["review_required_area"] == 0.0


def test_case_343_parking_common_maps_to_parking():
    records = [
        {
            "guid": "parking-common",
            "element_id": "P-1",
            "zone_name": "",
            "story": "B1",
            "area": 88.0,
            "category": "",
            "coownership": "車公",
        }
    ]

    result = extract_area_buckets(records)

    assert result["parking_area"] == 88.0
    assert result["general_common_area"] == 0.0
    assert result["review_required_area"] == 0.0
