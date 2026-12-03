
from services.medicine_catalog import Medicine
from services.medicine_matcher import match_medicine, search_medicines


def med(id, generic, strength, brands=()):
    return Medicine(id, generic, tuple(brands), strength, "tablet", False)


CATALOG = [
    med("1", "amoxicillin", "500mg", ["Amoxil"]),
    med("2", "amoxicillin", "250mg", ["Amoxil"]),
    med("3", "paracetamol", "500mg", ["Panadol", "Calpol"]),
    med("4", "ibuprofen", "400mg", ["Brufen"]),
]


def test_brand_name_finds_generic():
    result = match_medicine("Panadol", CATALOG)
    assert result.medicine.generic_name == "paracetamol"


def test_typo_is_tolerated():
    result = match_medicine("amoxcilin", CATALOG)
    assert result.medicine.generic_name == "amoxicillin"


def test_strength_picks_the_right_row():
    assert match_medicine("amoxicillin 250mg", CATALOG).medicine.id == "2"
    assert match_medicine("amoxicillin 500", CATALOG).medicine.id == "1"


def test_prescription_shorthand():
    result = match_medicine("Amox 500 tds", CATALOG)
    assert result.medicine.id == "1"


def test_gibberish_returns_none():
    assert match_medicine("zzqxv", CATALOG) is None


def test_empty_or_only_noise_returns_none():
    assert match_medicine("   ", CATALOG) is None
    assert match_medicine("tabs 500mg", CATALOG) is None


def test_search_returns_several_strengths_best_first():
    results = search_medicines("amoxicillin", CATALOG)
    assert [r.medicine.id for r in results] == ["2", "1"]  # tie: smaller strength first
    assert all(0 <= r.confidence <= 1 for r in results)
