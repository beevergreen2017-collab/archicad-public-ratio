"""Pure public-ratio calculation core.

This module has no Archicad, MCP, CSV, or filesystem dependencies.
"""

from __future__ import annotations

from decimal import Decimal, getcontext
from typing import Any


getcontext().prec = 28


def _decimal(value: Any) -> Decimal:
    if value in (None, ""):
        raise ValueError("required numeric input is missing.")
    return Decimal(str(value))


def compute_public_ratio(
    private_area,
    limited_common_area,
    general_common_gross,
    resident_share,
):
    """Compute public-ratio values using registered-share splitting.

    `resident_share` is project-specific registration ownership data. It must
    be supplied by an external project registry or verified source.
    """

    private = _decimal(private_area)
    limited = _decimal(limited_common_area)
    general_gross = _decimal(general_common_gross)
    share = _decimal(resident_share)

    if private <= 0:
        raise ValueError("private_area must be greater than zero.")
    if share < 0 or share > 1:
        raise ValueError("resident_share must be between zero and one.")

    general_resident = general_gross * share
    shared = limited + general_resident
    registered = private + shared
    public_ratio_registered = shared / registered
    public_ratio_vs_private = shared / private

    return {
        "private_area": float(private),
        "limited_common_area": float(limited),
        "general_common_gross": float(general_gross),
        "resident_share": float(share),
        "general_common_resident_area": float(general_resident),
        "shared_area": float(shared),
        "registered_area": float(registered),
        "public_ratio_registered": float(public_ratio_registered),
        "public_ratio_registered_percent": float(public_ratio_registered * Decimal("100")),
        "public_ratio_vs_private": float(public_ratio_vs_private),
        "public_ratio_vs_private_percent": float(public_ratio_vs_private * Decimal("100")),
        "public_ratio": float(public_ratio_registered),
        "public_ratio_percent": float(public_ratio_registered * Decimal("100")),
    }
