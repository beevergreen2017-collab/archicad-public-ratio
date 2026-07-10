import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from grouped_report import group_zone_records


def load_sample_records():
    return json.loads((ROOT / "fixtures" / "sample_grouped_report_input.json").read_text(encoding="utf-8"))


def by_key(rows):
    return {(row["zone_name"], row["category"], row["coownership"]): row for row in rows}


def test_same_grouping_key_is_merged():
    rows = by_key(group_zone_records(load_sample_records()))

    row = rows[("住宅", "H-2", "專有部分")]

    assert row["count"] == 2
    assert abs(row["total_area"] - 30.75) <= 0.001


def test_different_grouping_keys_are_not_merged():
    rows = by_key(group_zone_records(load_sample_records()))

    assert len(rows) == 3
    assert rows[("住宅", "H-2", "全部共有")]["count"] == 1
    assert rows[("停車空間", "O-5", "全部共有")]["count"] == 1


def test_area_and_count_totals_are_preserved():
    records = load_sample_records()
    grouped = group_zone_records(records)

    input_area = sum(float(record["area"]) for record in records)
    grouped_area = sum(row["total_area"] for row in grouped)
    grouped_count = sum(row["count"] for row in grouped)

    assert abs(grouped_area - input_area) <= 0.001
    assert grouped_count == len(records)
