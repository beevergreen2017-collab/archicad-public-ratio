import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from line_item_mapping import map_grouped_rows_to_line_items
from registry_loader import get_bucket_by_id, get_line_item_by_id, load_bucket_registry, load_line_item_registry


EXPECTED_MAPPINGS = [
    ("\u4f4f\u5b85", "PR_LINE_RESIDENTIAL", "PRIVATE"),
    ("\u967d\u81fa", "PR_LINE_BALCONY", "PRIVATE"),
    ("\u5e97\u92ea\u8a3a\u6240", "PR_LINE_COMMERCIAL_CLINIC", "PRIVATE"),
    ("\u5171\u540c\u51fa\u5165\u7a7a\u9593", "PR_LINE_COMMON_ENTRY", "LIMITED_COMMON"),
    ("\u5171\u540c\u51fa\u5165\u7a7a\u9593(\u4e0d\u8a08\u5bb9)", "PR_LINE_COMMON_ENTRY_NON_FAR", "LIMITED_COMMON"),
    ("\u5171\u540c\u51fa\u5165\u7a7a\u9593(\u68af\u5ef3)", "PR_LINE_LOBBY", "LIMITED_COMMON"),
    ("\u6a5f\u96fb\u8a2d\u5099\u7a7a\u9593", "PR_LINE_MEP", "LIMITED_COMMON"),
    ("\u516c\u5171\u4f7f\u7528\u7a7a\u9593", "PR_LINE_PUBLIC_USE", "GENERAL_COMMON"),
    ("\u505c\u8eca\u7a7a\u9593", "PR_LINE_PARKING", "PARKING"),
]


def map_single_zone_name(zone_name):
    result = map_grouped_rows_to_line_items(
        [
            {
                "zone_name": zone_name,
                "category": "",
                "coownership": "",
                "count": 1,
                "total_area": 1.0,
            }
        ]
    )
    assert len(result) == 1
    return result[0]


def test_current_mapping_outputs_match_registry_definitions():
    buckets = load_bucket_registry()
    line_items = load_line_item_registry()

    for zone_name, line_item_id, bucket_id in EXPECTED_MAPPINGS:
        registry_line_item = get_line_item_by_id(line_items, line_item_id)
        registry_bucket = get_bucket_by_id(buckets, bucket_id)
        mapped = map_single_zone_name(zone_name)

        assert registry_line_item is not None
        assert registry_bucket is not None
        assert registry_line_item["bucket"] == bucket_id
        assert mapped["line_item"] == registry_line_item["excel_line_item_zh"]
        assert mapped["bucket"] == registry_bucket["display_name_en"]
