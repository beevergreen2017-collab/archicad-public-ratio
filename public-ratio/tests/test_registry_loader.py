import sys
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from registry_loader import (
    get_bucket_by_id,
    get_line_item_by_id,
    get_resident_share_by_case_id,
    load_bucket_registry,
    load_line_item_registry,
    load_resident_share_registry,
)


def write_yaml(path, data):
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_loads_buckets():
    buckets = load_bucket_registry()

    assert len(buckets) >= 5
    assert get_bucket_by_id(buckets, "PRIVATE") is not None


def test_loads_line_items():
    line_items = load_line_item_registry()

    assert len(line_items) >= 10
    assert get_line_item_by_id(line_items, "PR_LINE_RESIDENTIAL") is not None


def test_validates_known_bucket_private():
    buckets = load_bucket_registry()
    private = get_bucket_by_id(buckets, "PRIVATE")

    assert private["display_name_en"] == "Private"
    assert private["calculation_role"] == "private_area"


def test_validates_known_line_item_residential():
    line_items = load_line_item_registry()
    residential = get_line_item_by_id(line_items, "PR_LINE_RESIDENTIAL")

    assert residential["bucket"] == "PRIVATE"
    assert residential["excel_line_item_zh"] == "住宅"
    assert residential["requires_review"] is False


def test_every_line_item_references_existing_bucket():
    buckets = load_bucket_registry()
    bucket_ids = {bucket["id"] for bucket in buckets}

    for item in load_line_item_registry():
        assert item["bucket"] in bucket_ids


def test_missing_lookup_returns_none():
    assert get_bucket_by_id(load_bucket_registry(), "NO_SUCH_BUCKET") is None
    assert get_line_item_by_id(load_line_item_registry(), "NO_SUCH_LINE_ITEM") is None


def test_duplicate_bucket_ids_raise_value_error(tmp_path):
    path = tmp_path / "buckets.yaml"
    write_yaml(
        path,
        {
            "buckets": [
                {"id": "PRIVATE"},
                {"id": "PRIVATE"},
            ]
        },
    )

    with pytest.raises(ValueError, match="Duplicate bucket registry id"):
        load_bucket_registry(path)


def test_duplicate_line_item_ids_raise_value_error(tmp_path):
    path = tmp_path / "line_items.yaml"
    write_yaml(
        path,
        {
            "line_items": [
                {"id": "PR_LINE_TEST", "bucket": "PRIVATE"},
                {"id": "PR_LINE_TEST", "bucket": "PRIVATE"},
            ]
        },
    )

    with pytest.raises(ValueError, match="Duplicate line item registry id"):
        load_line_item_registry(path)


def test_unknown_line_item_bucket_raises_value_error(tmp_path):
    path = tmp_path / "line_items.yaml"
    write_yaml(
        path,
        {
            "line_items": [
                {"id": "PR_LINE_BAD_BUCKET", "bucket": "NO_SUCH_BUCKET"},
            ]
        },
    )

    with pytest.raises(ValueError, match="unknown bucket"):
        load_line_item_registry(path)


def test_loads_resident_share_registry():
    entries = load_resident_share_registry()

    assert get_resident_share_by_case_id(entries, "case_343") is not None


def test_case_343_resident_share_entry_is_registration_grade():
    entries = load_resident_share_registry()
    entry = get_resident_share_by_case_id(entries, "case_343")

    assert entry["basis"] == "registered"
    assert entry["confidence"] == "high"
    assert entry["resident_share"] == 0.29020
    assert entry["parking_share"] == 0.70980
    assert entry["resident_numerator"] == 29020
    assert entry["parking_numerator"] == 70980
    assert entry["denominator"] == 100000
    assert entry["derivation"]["resident_numerator"] == 29020
    assert entry["derivation"]["parking_numerator"] == 70980
    assert entry["derivation"]["denominator"] == 100000


def test_missing_registered_numerator_raises_value_error(tmp_path):
    path = tmp_path / "resident_shares.yaml"
    write_yaml(
        path,
        {
            "resident_shares": [
                {
                    "case_id": "bad_registered",
                    "basis": "registered",
                    "parking_numerator": 99999,
                    "denominator": 100000,
                    "confidence": "high",
                    "source_doc": "test",
                    "as_of_date": "2026-06-05",
                }
            ]
        },
    )

    with pytest.raises(ValueError, match="missing resident_numerator"):
        load_resident_share_registry(path)


def test_registered_numerators_must_close(tmp_path):
    path = tmp_path / "resident_shares.yaml"
    write_yaml(
        path,
        {
            "resident_shares": [
                {
                    "case_id": "bad_closure",
                    "basis": "registered",
                    "resident_numerator": 29020,
                    "parking_numerator": 70000,
                    "denominator": 100000,
                    "confidence": "high",
                    "source_doc": "test",
                    "as_of_date": "2026-06-05",
                }
            ]
        },
    )

    with pytest.raises(ValueError, match="sum to denominator"):
        load_resident_share_registry(path)


def test_non_registered_basis_is_not_supported(tmp_path):
    path = tmp_path / "resident_shares.yaml"
    write_yaml(
        path,
        {
            "resident_shares": [
                {
                    "case_id": "unsupported_basis",
                    "resident_share": None,
                    "basis": "legacy",
                    "derivation": {},
                    "confidence": "high",
                    "source_doc": "test",
                    "as_of_date": "2026-06-05",
                }
            ]
        },
    )

    with pytest.raises(ValueError, match="restore from git history"):
        load_resident_share_registry(path)
