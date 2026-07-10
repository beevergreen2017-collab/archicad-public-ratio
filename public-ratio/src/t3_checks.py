#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T3 calculation checks (tier 3 of the GUI metadata governance).

Three checks, each tri-state:
    PASS          - inputs present, check satisfied
    FAIL          - inputs present, check violated
    NOT_CONNECTED - one or more required inputs absent (grey light)

Design rules (see LIVE_PANEL_SPEC.md section 2):
  * Pure functions. No I/O, no Archicad calls, no defaults injected here.
  * A check may only go PASS/FAIL when ALL of its inputs exist.
  * Reasons are machine-readable codes plus human text; ASCII only.

Check identities:
  T3-1 REGISTRY_CLOSURE  - registered shares close exactly
                           (residential + parking == denominator, integers)
  T3-2 AREA_CHAIN        - live zone aggregates reconcile with registered
                           area facts within tolerance (per pool + exclusive)
  T3-3 RATIO_GOLDEN      - computed public ratio hits the golden value
                           within tolerance (percentage points)
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

PASS = "PASS"
FAIL = "FAIL"
NOT_CONNECTED = "NOT_CONNECTED"

CHECK_REGISTRY_CLOSURE = "T3-1_REGISTRY_CLOSURE"
CHECK_AREA_CHAIN = "T3-2_AREA_CHAIN"
CHECK_RATIO_GOLDEN = "T3-3_RATIO_GOLDEN"


@dataclass
class CheckResult:
    key: str
    state: str                      # PASS / FAIL / NOT_CONNECTED
    reason: str                     # short ASCII explanation
    observed: Optional[Any] = None
    expected: Optional[Any] = None
    details: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "tier": "T3",
            "state": self.state,
            "reason": self.reason,
            "observed": self.observed,
            "expected": self.expected,
            "details": list(self.details),
        }


# ---------------------------------------------------------------- T3-1
def check_registry_closure(registry) -> CheckResult:
    """Registered shares must close exactly. Integer arithmetic only.

    Input absent  -> NOT_CONNECTED (registry not loaded)
    Note: registry_loader already hard-fails on closure at load time.
    This check re-verifies independently (two-way self-audit principle);
    it must NOT trust the loader.
    """
    if registry is None or registry.shares is None:
        return CheckResult(CHECK_REGISTRY_CLOSURE, NOT_CONNECTED,
                           "registry not loaded")
    s = registry.shares
    for name in ("residential", "parking", "denominator"):
        v = getattr(s, name, None)
        if v is None:
            return CheckResult(CHECK_REGISTRY_CLOSURE, NOT_CONNECTED,
                               "share field missing: %s" % name)
        if not isinstance(v, int):
            return CheckResult(CHECK_REGISTRY_CLOSURE, FAIL,
                               "share field not integer: %s" % name,
                               observed=repr(v))
    total = s.residential + s.parking
    if total != s.denominator:
        return CheckResult(
            CHECK_REGISTRY_CLOSURE, FAIL,
            "shares do not close",
            observed=total, expected=s.denominator,
            details=["residential=%d" % s.residential,
                     "parking=%d" % s.parking])
    return CheckResult(
        CHECK_REGISTRY_CLOSURE, PASS,
        "closure exact",
        observed="%d + %d = %d" % (s.residential, s.parking, s.denominator),
        expected=s.denominator)


# ---------------------------------------------------------------- T3-2
def check_area_chain(registry, live_agg) -> CheckResult:
    """Live zone aggregates vs registered area facts.

    The two sides use DIFFERENT measurement conventions (license-drawing
    vs registration survey); the per-figure diff table is the primary
    deliverable of this check. Two tolerance modes:
      * single dial (default): registry.tolerances.area_m2 gates every
        figure. For a real case the convention gap (e.g. ~128 m2 on the
        main figure) dwarfs the 0.5 m2 dial, so T3-2 sits red - it acts
        as a strict reconciliation gate, not an acceptance band.
      * per-item (registry.t3_2_tolerances, policy per_item_abs): each
        registered figure carries its own absolute tolerance (the known
        license-vs-registration diff x a multiplier). T3-2 then reads as
        a REGRESSION alarm - green = "the known convention diffs have not
        drifted"; red names the pool(s) that moved beyond tolerance.
    A figure with no per-item tolerance (e.g. exclusive_total, whose
    main/balcony parts are gated individually) is shown but not gated.
    Pool entries: {"raw": x} compares live raw vs x; {"effective": y}
    compares live_raw * share_factor vs y.
    Absent t3_2_tolerances -> single-dial fallback; old cases unchanged.
    """
    import compute as _c
    if registry is None:
        return CheckResult(CHECK_AREA_CHAIN, NOT_CONNECTED,
                           "registry not loaded")
    ra = registry.registered_areas
    if ra is None or ra.exclusive_total is None or not ra.pools:
        return CheckResult(CHECK_AREA_CHAIN, NOT_CONNECTED,
                           "registered area facts not supplied (TBV)")
    if any(not v for v in ra.pools.values()):
        return CheckResult(CHECK_AREA_CHAIN, NOT_CONNECTED,
                           "registered pool area missing (TBV)")
    if live_agg is None:
        return CheckResult(CHECK_AREA_CHAIN, NOT_CONNECTED,
                           "live model not connected")
    if live_agg.unclassified_count > 0:
        return CheckResult(
            CHECK_AREA_CHAIN, FAIL,
            "unclassified zones present: %d" % live_agg.unclassified_count,
            details=sorted(live_agg.unclassified_values)[:20])

    t32 = getattr(registry, "t3_2_tolerances", None)
    per_item = t32 is not None and t32.policy == "per_item_abs"
    single_tol = registry.tolerances.area_m2
    diffs = []
    ok = True
    exceeded = []

    def cmp(label, figure_id, live_v, reg_v):
        nonlocal ok
        d = live_v - reg_v
        if per_item:
            tol = t32.tol_by_figure.get(figure_id)
        else:
            tol = single_tol
        if tol is None:
            diffs.append("%s: live=%.3f reg=%.3f diff=%+.3f (not gated)"
                         % (label, live_v, reg_v, d))
            return
        over = abs(d) > tol
        diffs.append("%s: live=%.3f reg=%.3f diff=%+.3f / tol +/-%.3f%s"
                     % (label, live_v, reg_v, d, tol,
                        " EXCEEDED" if over else ""))
        if over:
            ok = False
            if per_item:
                exceeded.append(t32.name_by_figure.get(figure_id,
                                                       figure_id))
            else:
                exceeded.append(label)

    cmp("exclusive_total", "exclusive_total",
        live_agg.exclusive_total, ra.exclusive_total)
    if ra.exclusive_main is not None:
        cmp("exclusive_main", "exclusive_main",
            live_agg.exclusive_main, ra.exclusive_main)
    if ra.exclusive_balcony is not None:
        cmp("exclusive_balcony", "exclusive_balcony",
            live_agg.exclusive_balcony, ra.exclusive_balcony)

    for pool_key, entry in sorted(ra.pools.items()):
        live_raw = live_agg.pool_raw.get(pool_key)
        if live_raw is None:
            ok = False
            exceeded.append(pool_key)
            diffs.append("pool %s: no live zones mapped" % pool_key)
            continue
        if "raw" in entry:
            cmp("pool %s (raw)" % pool_key, pool_key, live_raw,
                entry["raw"])
        else:
            f = _c.pool_factor(registry, pool_key)
            cmp("pool %s (effective)" % pool_key, pool_key, live_raw * f,
                entry["effective"])

    extra = set(live_agg.pool_raw) - set(ra.pools)
    if extra:
        ok = False
        exceeded.extend(sorted(extra))
        diffs.append("live pools without registered fact: %s"
                     % ",".join(sorted(extra)))

    if ok:
        mode = ("per-item (per_item_abs)" if per_item
                else "%.3f m2" % single_tol)
        return CheckResult(CHECK_AREA_CHAIN, PASS,
                           "all figures within tolerance (%s)" % mode,
                           details=diffs)
    if per_item:
        reason = ("T3-2 regression: figure(s) moved beyond per-item "
                  "tolerance: %s" % ", ".join(exceeded))
    else:
        reason = ("reconciliation exceeded tolerance %.3f m2"
                  % single_tol)
    return CheckResult(CHECK_AREA_CHAIN, FAIL, reason, details=diffs)


# ---------------------------------------------------------------- T3-3
def check_ratio_golden(registry) -> CheckResult:
    """REGISTRY-INTERNAL consistency: the public ratio implied by the
    registered facts (formula PR-1 on registered areas + shares) must
    hit the golden value within tolerances.ratio_pp.

    The live BIM ratio deliberately does NOT feed this check: BIM and
    registration use different measurement conventions, so an exact
    BIM-vs-golden match is not a meaningful gate. The BIM value is a
    parallel display track; its gap to the registered value is the
    business of T3-2's diff table.
    """
    import compute as _c
    if registry is None or registry.golden is None:
        return CheckResult(CHECK_RATIO_GOLDEN, NOT_CONNECTED,
                           "registry/golden not loaded")
    g = registry.golden.public_ratio
    if g is None:
        return CheckResult(CHECK_RATIO_GOLDEN, NOT_CONNECTED,
                           "golden public ratio not supplied (TBV)")
    rr = _c.registered_ratio(registry)
    if rr is None:
        return CheckResult(CHECK_RATIO_GOLDEN, NOT_CONNECTED,
                           "registered area facts incomplete (TBV)")
    tol_pp = registry.tolerances.ratio_pp
    r = rr["public_ratio"]
    diff_pp = abs(r - g) * 100.0
    obs = "%.4f%%" % (r * 100.0)
    exp = "%.4f%%" % (g * 100.0)
    if diff_pp <= tol_pp:
        return CheckResult(CHECK_RATIO_GOLDEN, PASS,
                           "golden hit (diff %.4f pp <= %.4f pp)"
                           % (diff_pp, tol_pp),
                           observed=obs, expected=exp)
    return CheckResult(CHECK_RATIO_GOLDEN, FAIL,
                       "registered-implied ratio misses golden "
                       "(diff %.4f pp > %.4f pp) - check golden "
                       "provenance vs registration table version"
                       % (diff_pp, tol_pp),
                       observed=obs, expected=exp)


def run_all(registry, live_agg) -> List[CheckResult]:
    """Run the three checks in canonical order."""
    return [
        check_registry_closure(registry),
        check_area_chain(registry, live_agg),
        check_ratio_golden(registry),
    ]
