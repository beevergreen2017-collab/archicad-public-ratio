import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from batch_pretag_zones import classify_zone_name, load_rules


RULES = load_rules(ROOT / "rules" / "pretag_rules.yaml")


def classify(name):
    return classify_zone_name(name, RULES)


def test_residential_main_area():
    result = classify("\u4f4f\u5b85")
    assert result.category == "MAIN_RESIDENTIAL"
    assert result.confidence == "HIGH"


def test_commercial_main_area():
    result = classify("\u5e97\u92ea")
    assert result.category == "MAIN_COMMERCIAL"
    assert result.confidence == "HIGH"


def test_residential_balcony_attached_rule_wins():
    result = classify("\u4f4f\u5b85\u967d\u53f0")
    assert result.category == "ATTACHED_BALCONY"
    assert result.multi_match is True
    assert "main_residential" in result.other_matches


def test_common_entry_non_far_specific_rule_wins():
    result = classify("\u5171\u540c\u51fa\u5165\u4e0d\u8a08\u5bb9")
    assert result.category == "LC_ENTRY_NON_FAR"
    assert result.confidence == "HIGH"


def test_common_entry_lobby():
    result = classify("\u5171\u540c\u51fa\u5165\u68af\u5ef3")
    assert result.category == "LC_LOBBY"
    assert result.confidence == "HIGH"


def test_mep_is_ambiguous():
    result = classify("\u6a5f\u96fb\u8a2d\u5099")
    assert result.category == "LC_MEP"
    assert result.confidence == "AMBIGUOUS"


def test_refuge_floor_is_gc_other_ambiguous():
    result = classify("\u907f\u96e3\u5c64")
    assert result.category == "GC_OTHER"
    assert result.confidence == "AMBIGUOUS"


def test_unknown_is_unclassified():
    result = classify("XYZ\u672a\u77e5")
    assert result.category == "UNCLASSIFIED"
    assert result.confidence == "UNCLASSIFIED"
