import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from public_ratio import compute_public_ratio


def test_case_343_domain_e2e_public_ratio():
    fixture = json.loads((ROOT / "fixtures" / "case_343_fixture.json").read_text(encoding="utf-8"))
    inputs = fixture["inputs"]
    expected = fixture["expected"]

    result = compute_public_ratio(
        private_area=inputs["PrivateArea"],
        limited_common_area=inputs["LimitedCommonArea"],
        general_common_gross=inputs["GeneralCommonGross"],
        resident_share=inputs["ResidentShare"],
    )

    assert abs(result["public_ratio_registered"] - expected["ExpectedPublicRatioRegistered"]) <= 0.001
    assert result["general_common_resident_area"] > 0
    assert result["registered_area"] == result["private_area"] + result["shared_area"]
