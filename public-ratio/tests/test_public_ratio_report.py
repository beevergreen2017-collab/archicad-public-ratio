import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from domain_pipeline import run_public_ratio_domain_pipeline
from public_ratio import compute_public_ratio
from public_ratio_report import generate_public_ratio_report, render_public_ratio_report_markdown


def build_golden_pipeline_result():
    fixture = json.loads((ROOT / "fixtures" / "case_343_fixture.json").read_text(encoding="utf-8"))
    inputs = fixture["inputs"]
    buckets = {
        "private_area": inputs["PrivateArea"],
        "limited_common_area": inputs["LimitedCommonArea"],
        "general_common_area": inputs["GeneralCommonGross"],
        "parking_area": 0.0,
        "review_required_area": 0.0,
    }
    return {
        "buckets": buckets,
        "public_ratio": compute_public_ratio(
            private_area=buckets["private_area"],
            limited_common_area=buckets["limited_common_area"],
            general_common_gross=buckets["general_common_area"],
            resident_share=inputs["ResidentShare"],
        ),
    }


def test_generate_public_ratio_report_object():
    report = generate_public_ratio_report(
        build_golden_pipeline_result(),
        project_name="a 343-unit urban-renewal case",
        generated_at="2026-06-04T00:00:00+00:00",
    )

    assert report["project_name"] == "a 343-unit urban-renewal case"
    assert report["private_area"] == 11681.48
    assert report["limited_common_area"] == 3781.47
    assert report["general_common_area"] == 7760.53
    assert report["parking_area"] == 0.0
    assert report["review_required_area"] == 0.0
    assert abs(report["public_ratio_registered"] - 0.3406) <= 0.001
    assert abs(report["public_ratio_percent"] - report["public_ratio_registered_percent"]) <= 0.0001


def test_render_public_ratio_report_markdown():
    report = generate_public_ratio_report(
        build_golden_pipeline_result(),
        project_name="a 343-unit urban-renewal case",
        generated_at="2026-06-04T00:00:00+00:00",
    )

    markdown = render_public_ratio_report_markdown(report)

    assert "# Public Ratio Report - a 343-unit urban-renewal case" in markdown
    assert "Private Area: 11681.48" in markdown
    assert "Limited Common: 3781.47" in markdown
    assert "General Common: 7760.53" in markdown
    assert "Parking: 0.00" in markdown
    assert "Review Required: 0.00" in markdown
    assert "Resident Share: 0.29020" in markdown
    assert "Public Ratio Registered: 34.0590%" in markdown
    assert "Public Ratio vs Private:" in markdown


def test_golden_fixture_report_output():
    report = generate_public_ratio_report(
        build_golden_pipeline_result(),
        project_name="a 343-unit urban-renewal case",
        generated_at="2026-06-04T00:00:00+00:00",
    )

    assert abs(report["private_area"] - 11681.48) <= 0.01
    assert abs(report["limited_common_area"] - 3781.47) <= 0.01
    assert abs(report["general_common_area"] - 7760.53) <= 0.01
    assert report["parking_area"] == 0.0
    assert report["review_required_area"] == 0.0
    assert abs(report["public_ratio_registered"] - 0.3406) <= 0.001
