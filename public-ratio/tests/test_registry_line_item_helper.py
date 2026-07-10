import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from registry_line_item_helper import make_line_item_from_registry
from registry_loader import load_bucket_registry, load_line_item_registry


def registries():
    return {
        "buckets": load_bucket_registry(),
        "line_items": load_line_item_registry(),
    }


def test_residential_line_item_from_registry():
    item = make_line_item_from_registry("PR_LINE_RESIDENTIAL", 10, registries())

    assert item == {
        "line_item": "住宅",
        "bucket": "Private",
        "total_area": 10.0,
        "line_item_id": "PR_LINE_RESIDENTIAL",
        "bucket_id": "PRIVATE",
    }


def test_common_entry_non_far_line_item_from_registry():
    item = make_line_item_from_registry("PR_LINE_COMMON_ENTRY_NON_FAR", "12.5", registries())

    assert item["line_item"] == "共同出入空間(不計容)"
    assert item["bucket"] == "Limited Common"
    assert item["total_area"] == 12.5
    assert item["bucket_id"] == "LIMITED_COMMON"


def test_parking_line_item_from_registry():
    item = make_line_item_from_registry("PR_LINE_PARKING", 20, registries())

    assert item["line_item"] == "停車空間"
    assert item["bucket"] == "Parking"
    assert item["bucket_id"] == "PARKING"


def test_unknown_line_item_id_raises_value_error():
    with pytest.raises(ValueError, match="Unknown public-ratio line item id"):
        make_line_item_from_registry("NO_SUCH_LINE_ITEM", 1, registries())


def test_invalid_bucket_reference_raises_value_error():
    bad_registries = {
        "buckets": [{"id": "PRIVATE"}],
        "line_items": [
            {
                "id": "PR_LINE_BAD_BUCKET",
                "display_name_zh": "Bad",
                "bucket": "NO_SUCH_BUCKET",
            }
        ],
    }

    with pytest.raises(ValueError, match="references unknown bucket"):
        make_line_item_from_registry("PR_LINE_BAD_BUCKET", 1, bad_registries)


def test_bucket_without_runtime_name_mapping_raises_value_error():
    bad_registries = {
        "buckets": [{"id": "CUSTOM_BUCKET"}],
        "line_items": [
            {
                "id": "PR_LINE_CUSTOM",
                "display_name_zh": "Custom",
                "bucket": "CUSTOM_BUCKET",
            }
        ],
    }

    with pytest.raises(ValueError, match="no runtime bucket name mapping"):
        make_line_item_from_registry("PR_LINE_CUSTOM", 1, bad_registries)
