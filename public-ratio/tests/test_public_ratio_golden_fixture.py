import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from public_ratio import compute_public_ratio


def test_compute_public_ratio_matches_case_343_golden_fixture():
    fixture = json.loads((ROOT / "fixtures" / "case_343_fixture.json").read_text(encoding="utf-8"))
    inputs = fixture["inputs"]
    expected = fixture["expected"]
    tolerance = fixture["tolerance"]["ExpectedPublicRatioRegistered"]

    result = compute_public_ratio(
        private_area=inputs["PrivateArea"],
        limited_common_area=inputs["LimitedCommonArea"],
        general_common_gross=inputs["GeneralCommonGross"],
        resident_share=inputs["ResidentShare"],
    )

    assert abs(result["public_ratio_registered"] - expected["ExpectedPublicRatioRegistered"]) <= tolerance
    assert abs(result["public_ratio_percent"] - expected["ExpectedPublicRatioRegistered"] * 100) <= tolerance * 100


def test_compute_public_ratio_requires_resident_share():
    with pytest.raises(TypeError):
        compute_public_ratio(
            private_area=11681.48,
            limited_common_area=3781.4,
            general_common_gross=7766.9,
        )


def test_compute_public_ratio_rejects_missing_resident_share():
    with pytest.raises(ValueError, match="required numeric input is missing"):
        compute_public_ratio(
            private_area=11681.48,
            limited_common_area=3781.4,
            general_common_gross=7766.9,
            resident_share=None,
        )
