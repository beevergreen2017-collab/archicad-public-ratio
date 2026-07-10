#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L2-4 validation harness (L2-7 composite key): run the household-mapping
resolver over a deed roster and tally matched / hold / unmatched / erratum
against the BIM exclusive (story, TAI_Household) pair set.

COMPOSITE KEY (ADR-004 / L2-7): the unit code is bare and reused across floors,
so the join key is (story, code), NOT the bare code. Matching a bare code set
would be many-to-one and FALSE-PASS (343 deed rows all "match" ~49 bare keys,
unmatched=0, but Phase 3 could not tell B1@2F from B1@3F). We match the
composite (NFKC story, resolver code) against the BIM (NFKC story, unit) pairs.

Offline by default: a built-in SYNTHETIC roster (fake codes, no real deed data,
no PII) + derived pair set + a self-check asserting the expected tally
(8/6/1/1/2). Stage 3 (on-machine):
    python -X utf8 scripts/validate_household_mapping.py \
        --roster <deed_roster.json> --bim-keys <bim_pairs.json>
where bim_pairs.json is dump_exclusive_keys.py's output. Neither file is
committed (the roster + pair set are PII, sourced externally).

PII-safe: AGGREGATE counts; the matched set (the residential roster) is never
itemized, and unmatched is a {(building, floor): count} histogram with codes
REDACTED. hold (blank deed) and erratum (structural SB1-5) are non-PII and
stay itemized. Story labels (floor names) are not PII and are reported so a
label-format drift surfaces instead of silently becoming unmatched.

roster JSON     = [{"deed": "<code>", "story": "<floor label>"}, ...]
bim_pairs JSON  = [{"story": "<floor label>", "unit": "<TAI_Household>"}, ...]
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_PR_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(_PR_ROOT, "src"))

import household_mapping_loader as loader  # noqa: E402
import household_mapping_resolver as resolver  # noqa: E402

_norm = resolver._norm   # NFKC + strip, shared with the resolver


def _building(deed):
    """Coarse building bucket from a deed code (leading letters, ignoring a
    store S prefix): A3 -> A, SA1 -> A, B11 -> B. Lets unmatched be reported by
    building/floor without ever emitting the household code."""
    m = re.match(r"^S?([A-Za-z]+)", _norm(deed))
    return m.group(1) if m else "?"


# Synthetic roster: structure-only, deliberately fake. Exercises identity, the
# SB store erratum (B{n}@1F), the floor gate (B1@12F residential), HOLD (blank),
# and an unmatched (A3, dropped from the synthetic pair set below).
_SYNTH_ROSTER = [
    {"deed": "SA1", "story": "1F"},
    {"deed": "B1", "story": "1F"},     # erratum -> SB1
    {"deed": "B2", "story": "1F"},     # erratum -> SB2
    {"deed": "A1", "story": "2F"},
    {"deed": "A2", "story": "3F"},
    {"deed": "B1", "story": "12F"},    # identity (floor gate blocks erratum)
    {"deed": "", "story": "5F"},       # -> HOLD
    {"deed": "A3", "story": "4F"},     # dropped from pairs -> unmatched
]

_SYNTH_EXPECTED = {"total": 8, "matched": 6, "hold": 1,
                   "unmatched": 1, "erratum": 2}


def _synth_bim_pairs(rules):
    pairs = []
    for entry in _SYNTH_ROSTER[:-1]:   # all but A3 -> A3 unmatched
        code = resolver.resolve(rules, entry["deed"], entry["story"])
        if code != resolver.HOLD:
            pairs.append((entry["story"], code))
    return pairs


def validate(rules, roster, bim_pairs):
    """Return (tally, erratum_rows, hold_rows, unmatched_buckets).

    bim_pairs: iterable of (story, unit). Matching is composite: the roster's
    (NFKC story, resolver code) must be in the BIM (NFKC story, NFKC unit) set.
    erratum is a sub-tag. unmatched is returned ONLY as a
    {(building, floor): count} histogram - never raw residential codes."""
    suffix = rules.patterns[0].suffix
    bim_set = {(_norm(st), _norm(u)) for st, u in bim_pairs}
    tally = {"total": 0, "matched": 0, "hold": 0, "unmatched": 0, "erratum": 0}
    erratum_rows, hold_rows = [], []
    unmatched_buckets = {}
    for entry in roster:
        deed = entry.get("deed", "")
        story = entry.get("story", "")
        tally["total"] += 1
        code = resolver.resolve(rules, deed, story)
        if code == resolver.HOLD:
            tally["hold"] += 1
            hold_rows.append((deed, story))
            continue
        if code != _norm(deed) + suffix:   # erratum diverges from identity
            tally["erratum"] += 1
            erratum_rows.append((deed, story, code))
        if (_norm(story), _norm(code)) in bim_set:
            tally["matched"] += 1
        else:
            tally["unmatched"] += 1
            bucket = (_building(deed), _norm(story))
            unmatched_buckets[bucket] = unmatched_buckets.get(bucket, 0) + 1
    return tally, erratum_rows, hold_rows, unmatched_buckets


def _story_alignment(roster, bim_pairs):
    rs = {_norm(e.get("story", "")) for e in roster}
    bs = {_norm(st) for st, _ in bim_pairs}
    return sorted(rs), sorted(bs), sorted(rs - bs), sorted(bs - rs)


def _print_report(tally, erratum_rows, hold_rows, unmatched_buckets,
                  story_info, mode):
    rs, bs, only_roster, only_bim = story_info
    print("[INFO] mode=%s roster=%d matched=%d hold=%d unmatched=%d erratum=%d"
          % (mode, tally["total"], tally["matched"], tally["hold"],
             tally["unmatched"], tally["erratum"]))
    print("[INFO] roster stories=%s" % rs)
    print("[INFO] BIM stories=%s" % bs)
    if only_roster:
        print("[WARN] story labels only in roster (would be unmatched): %s"
              % only_roster)
    if only_bim:
        print("[INFO] story labels only in BIM: %s" % only_bim)
    for deed, story, code in erratum_rows:
        print("  [erratum] %s@%s -> %s" % (deed, story, code))
    for deed, story in hold_rows:
        print("  [hold]    %s@%s -> (unmappable)" % (deed or "<blank>", story))
    for (building, story), count in sorted(unmatched_buckets.items()):
        print("  [unmatched] %d code(s) @ %s (building %s; codes redacted)"
              % (count, story, building))
    print("[INFO] matched rows NOT itemized (PII-safe; residential roster "
          "stays aggregate); unmatched shown as building/floor buckets only")


def _load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--roster", default=None,
                    help="deed roster JSON [{deed, story}, ...] (external/PII; "
                         "omit for the built-in synthetic self-check)")
    ap.add_argument("--bim-keys", default=None,
                    help="BIM (story, unit) pairs JSON [{story, unit}, ...] "
                         "(dump_exclusive_keys.py output)")
    args = ap.parse_args(argv)

    rules = loader.load_rules()

    if args.roster is None:
        roster = _SYNTH_ROSTER
        bim_pairs = _synth_bim_pairs(rules)
        mode = "synthetic"
    else:
        roster = _load_json(args.roster)
        raw_pairs = _load_json(args.bim_keys) if args.bim_keys else []
        bim_pairs = [(p["story"], p["unit"]) for p in raw_pairs]
        mode = "live"

    tally, erratum_rows, hold_rows, unmatched_buckets = validate(
        rules, roster, bim_pairs)
    story_info = _story_alignment(roster, bim_pairs)
    _print_report(tally, erratum_rows, hold_rows, unmatched_buckets,
                  story_info, mode)

    if mode == "synthetic":
        if tally == _SYNTH_EXPECTED:
            print("[OK] synthetic self-check PASS")
            return 0
        print("[FAIL] synthetic tally %r != expected %r"
              % (tally, _SYNTH_EXPECTED))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
