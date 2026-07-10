import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from line_item_mapping import map_grouped_rows_to_line_items
from registry_line_item_helper import make_line_item_from_registry


KNOWN_CASES = [
    ("\u4f4f\u5b85", "PR_LINE_RESIDENTIAL"),
    ("\u967d\u81fa", "PR_LINE_BALCONY"),
    ("\u967d\u53f0", "PR_LINE_BALCONY"),
    ("\u5e97\u92ea\u8a3a\u6240", "PR_LINE_COMMERCIAL_CLINIC"),
    ("\u5171\u540c\u51fa\u5165\u7a7a\u9593", "PR_LINE_COMMON_ENTRY"),
    ("\u5171\u540c\u51fa\u5165\u7a7a\u9593(\u4e0d\u8a08\u5bb9)", "PR_LINE_COMMON_ENTRY_NON_FAR"),
    ("\u5171\u540c\u51fa\u5165\u7a7a\u9593(\u68af\u5ef3)", "PR_LINE_LOBBY"),
    ("\u6a5f\u96fb\u8a2d\u5099\u7a7a\u9593", "PR_LINE_MEP"),
    ("\u516c\u5171\u4f7f\u7528\u7a7a\u9593", "PR_LINE_PUBLIC_USE"),
    ("\u505c\u8eca\u7a7a\u9593", "PR_LINE_PARKING"),
]


def grouped_row(zone_name, total_area=123.45):
    return {
        "zone_name": zone_name,
        "category": "",
        "coownership": "",
        "count": 1,
        "total_area": total_area,
    }


def map_single(row):
    result = map_grouped_rows_to_line_items([row])
    assert len(result) == 1
    return result[0]


def test_current_mapping_matches_registry_backed_helper_for_known_cases():
    for zone_name, line_item_id in KNOWN_CASES:
        current = map_single(grouped_row(zone_name))
        registry = make_line_item_from_registry(line_item_id, 123.45)

        assert current["line_item"] == registry["line_item"]
        assert current["bucket"] == registry["bucket"]
        assert current["total_area"] == registry["total_area"]


def test_unknown_space_remains_review_required_without_registry_mapping():
    current = map_single(grouped_row("\u672a\u77e5\u7a7a\u9593", total_area=10.0))

    assert current["line_item"] == "Review Required"
    assert current["bucket"] == "Review Required"
    assert current["total_area"] == 10.0
