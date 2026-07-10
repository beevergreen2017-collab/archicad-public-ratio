"""Pure public-ratio report formatting layer."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def generate_public_ratio_report(
    domain_pipeline_result: dict[str, Any],
    *,
    project_name: str = "",
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Create a stable report object from a domain pipeline result."""

    buckets = domain_pipeline_result.get("buckets", {})
    public_ratio = domain_pipeline_result.get("public_ratio", {})
    resident_share_entry = domain_pipeline_result.get("resident_share_entry", {})
    basis = str(resident_share_entry.get("basis", ""))
    confidence = str(resident_share_entry.get("confidence", ""))

    return {
        "project_name": project_name,
        "private_area": float(buckets.get("private_area", 0.0)),
        "limited_common_area": float(buckets.get("limited_common_area", 0.0)),
        "general_common_area": float(buckets.get("general_common_area", 0.0)),
        "parking_area": float(buckets.get("parking_area", 0.0)),
        "review_required_area": float(buckets.get("review_required_area", 0.0)),
        "resident_share": float(public_ratio.get("resident_share", 0.0)),
        "general_common_resident_area": float(public_ratio.get("general_common_resident_area", 0.0)),
        "shared_area": float(public_ratio.get("shared_area", 0.0)),
        "registered_area": float(public_ratio.get("registered_area", 0.0)),
        "public_ratio_registered": float(public_ratio.get("public_ratio_registered", 0.0)),
        "public_ratio_registered_percent": float(public_ratio.get("public_ratio_registered_percent", 0.0)),
        "public_ratio_vs_private": float(public_ratio.get("public_ratio_vs_private", 0.0)),
        "public_ratio_vs_private_percent": float(public_ratio.get("public_ratio_vs_private_percent", 0.0)),
        "public_ratio_percent": float(public_ratio.get("public_ratio_registered_percent", 0.0)),
        "resident_share_basis": basis,
        "resident_share_confidence": confidence,
        "resident_share_source_doc": str(resident_share_entry.get("source_doc", "")),
        "resident_share_as_of_date": str(resident_share_entry.get("as_of_date", "")),
        "generated_at": generated_at or _now_iso(),
    }


def render_public_ratio_report_markdown(report: dict[str, Any]) -> str:
    """Render a public-ratio report object as Markdown."""

    project_name = report.get("project_name", "")
    title = "Public Ratio Report"
    if project_name:
        title = f"{title} - {project_name}"

    return "\n".join(
        [
            f"# {title}",
            "",
            f"Generated At: {report.get('generated_at', '')}",
            "",
            f"Private Area: {float(report.get('private_area', 0.0)):.2f}",
            f"Limited Common: {float(report.get('limited_common_area', 0.0)):.2f}",
            f"General Common: {float(report.get('general_common_area', 0.0)):.2f}",
            f"Parking: {float(report.get('parking_area', 0.0)):.2f}",
            f"Review Required: {float(report.get('review_required_area', 0.0)):.2f}",
            f"Resident Share: {float(report.get('resident_share', 0.0)):.5f}",
            f"General Common Resident Area: {float(report.get('general_common_resident_area', 0.0)):.2f}",
            f"Shared Area: {float(report.get('shared_area', 0.0)):.2f}",
            f"Registered Area: {float(report.get('registered_area', 0.0)):.2f}",
            f"Public Ratio Registered: {float(report.get('public_ratio_registered_percent', 0.0)):.4f}%",
            f"Public Ratio vs Private: {float(report.get('public_ratio_vs_private_percent', 0.0)):.4f}%",
            f"Resident Share Basis: {report.get('resident_share_basis', '')}",
            f"Resident Share Confidence: {report.get('resident_share_confidence', '')}",
            "",
        ]
    )
