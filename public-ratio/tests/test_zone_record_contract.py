import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from area_extraction import extract_area_buckets


REQUIRED_FIELDS = {"guid", "element_id", "zone_name", "story", "area", "category", "coownership"}


def test_sample_zone_record_contains_required_fields():
    record = {
        "guid": "guid-1",
        "element_id": "A101",
        "zone_name": "住宅",
        "story": "2F",
        "area": 10.0,
        "category": "H-2",
        "coownership": "專有部分：專有部分",
    }

    assert REQUIRED_FIELDS.issubset(record)


def test_missing_optional_like_values_do_not_crash_contract():
    record = {
        "guid": "guid-2",
        "element_id": "",
        "zone_name": "",
        "story": "",
        "area": 1.5,
        "category": "",
        "coownership": "",
    }

    result = extract_area_buckets([record])

    assert result["review_required_area"] == 1.5
    assert len(result["review_items"]) == 1


def test_area_must_be_float_convertible():
    record = {
        "guid": "guid-3",
        "element_id": "E3",
        "zone_name": "未知",
        "story": "1F",
        "area": "2.25",
        "category": "",
        "coownership": "",
    }

    result = extract_area_buckets([record])

    assert result["review_required_area"] == 2.25


def test_coownership_can_be_empty_string():
    record = {
        "guid": "guid-4",
        "element_id": "E4",
        "zone_name": "住宅",
        "story": "3F",
        "area": 20.0,
        "category": "H-2",
        "coownership": "",
    }

    result = extract_area_buckets([record])

    assert result["private_area"] == 20.0
