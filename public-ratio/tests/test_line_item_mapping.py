import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from line_item_mapping import map_grouped_rows_to_line_items


RESIDENTIAL = "\u4f4f\u5b85"
BALCONY_CANONICAL = "\u967d\u81fa"
PARKING_SPACE = "\u505c\u8eca\u7a7a\u9593"
ENTRY_NON_FAR = "\u5171\u540c\u51fa\u5165\u7a7a\u9593(\u4e0d\u8a08\u5bb9)"
REVIEW_REQUIRED = "Review Required"


def load_sample_rows():
    return json.loads((ROOT / "fixtures" / "sample_grouped_rows.json").read_text(encoding="utf-8"))


def by_line_item(rows):
    return {(row["line_item"], row["bucket"]): row for row in rows}


def test_residential_rows_map_to_residential_line_item_and_aggregate_area():
    rows = by_line_item(map_grouped_rows_to_line_items(load_sample_rows()))

    row = rows[(RESIDENTIAL, "Private")]

    assert abs(row["total_area"] - 35.75) <= 0.001


def test_balcony_maps_to_canonical_balcony_line_item():
    rows = by_line_item(map_grouped_rows_to_line_items(load_sample_rows()))

    row = rows[(BALCONY_CANONICAL, "Private")]

    assert abs(row["total_area"] - 8.5) <= 0.001


def test_parking_space_maps_to_parking_bucket():
    rows = by_line_item(map_grouped_rows_to_line_items(load_sample_rows()))

    row = rows[(PARKING_SPACE, "Parking")]

    assert abs(row["total_area"] - 125.0) <= 0.001


def test_common_entry_non_far_maps_to_limited_common():
    rows = by_line_item(map_grouped_rows_to_line_items(load_sample_rows()))

    row = rows[(ENTRY_NON_FAR, "Limited Common")]

    assert abs(row["total_area"] - 90.0) <= 0.001


def test_blank_zone_name_safe_category_fallback_maps_to_parking():
    rows = by_line_item(
        map_grouped_rows_to_line_items(
            [
                {
                    "zone_name": "",
                    "category": "O-5",
                    "coownership": "---",
                    "count": 1,
                    "total_area": 25.0,
                }
            ]
        )
    )

    assert rows[(PARKING_SPACE, "Parking")]["total_area"] == 25.0


def test_uncertain_blank_row_remains_review_required():
    rows = by_line_item(
        map_grouped_rows_to_line_items(
            [
                {
                    "zone_name": "",
                    "category": "G-3",
                    "coownership": "\u5c08\u6709\u90e8\u5206\uff1a\u5c08\u6709\u90e8\u5206",
                    "count": 1,
                    "total_area": 7.0,
                }
            ]
        )
    )

    assert rows[(REVIEW_REQUIRED, REVIEW_REQUIRED)]["total_area"] == 7.0


def test_unknown_rows_map_to_review_required():
    rows = by_line_item(map_grouped_rows_to_line_items(load_sample_rows()))

    row = rows[(REVIEW_REQUIRED, REVIEW_REQUIRED)]

    assert abs(row["total_area"] - 19.0) <= 0.001


def test_area_total_is_preserved():
    sample_rows = load_sample_rows()
    line_items = map_grouped_rows_to_line_items(sample_rows)

    input_area = sum(float(row["total_area"]) for row in sample_rows)
    output_area = sum(row["total_area"] for row in line_items)

    assert abs(output_area - input_area) <= 0.001
