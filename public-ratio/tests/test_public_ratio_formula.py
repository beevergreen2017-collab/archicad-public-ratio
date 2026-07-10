import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

CASE_343_FIXTURE_PATH = ROOT / "fixtures" / "case_343_fixture.json"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_case_343_registered_share_fixture_values():
    fixture = load_json(CASE_343_FIXTURE_PATH)
    inputs = fixture["inputs"]
    expected = fixture["expected"]

    assert inputs["PrivateArea"] == 11681.48
    assert inputs["LimitedCommonArea"] == 3781.47
    assert inputs["GeneralCommonGross"] == 7760.53
    assert inputs["ResidentShare"] == 0.29020
    assert inputs["ParkingShare"] == 0.70980
    assert expected["ExpectedPublicRatioRegistered"] == 0.3405902793688326


def test_case_343_share_conservation():
    fixture = load_json(CASE_343_FIXTURE_PATH)
    inputs = fixture["inputs"]
    tolerance = fixture["tolerance"]["ShareConservation"]

    assert abs(inputs["ResidentShare"] + inputs["ParkingShare"] - 1.0) <= tolerance
