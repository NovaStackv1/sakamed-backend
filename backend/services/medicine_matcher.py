"""match_medicine(text): turn messy input into a standard medicine.

Shared by /medicines/search, the prescription reader and the CSV importer.
Handles typos ("amoxcilin"), brand names ("Panadol" -> paracetamol),
and strength hints ("Amox 500 tds").
"""

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from services.medicine_catalog import Medicine, get_catalog

MIN_NAME_SCORE = 75  # below this the name is not a match (0-100)
STRENGTH_BONUS = 5  # same strength as asked: ranks higher
STRENGTH_PENALTY = 10  # different strength: still shown, ranks lower

# Words that appear on prescriptions but are not part of a medicine name.
NOISE_WORDS = {
    "tab",
    "tabs",
    "tablet",
    "tablets",
    "cap",
    "caps",
    "capsule",
    "capsules",
    "syrup",
    "susp",
    "inj",
    "po",
    "tds",
    "bd",
    "od",
    "qid",
    "prn",
    "stat",
    "x",
}

# A standalone number with an optional unit: "500", "500mg", "0.5 g".
# Not matched inside words like "b12" or typos like "5oo".
STRENGTH_RE = re.compile(r"(?<![a-z\d])(\d+(?:\.\d+)?)\s*(?:mg|mcg|g|ml|iu)?(?![a-z\d])")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")


@dataclass(frozen=True)
class MatchResult:
    medicine: Medicine
    confidence: float  # 0.0 to 1.0


def _split_query(text: str) -> tuple[str, float | None]:
    """Return (name part, strength number or None)."""
    cleaned = re.sub(r"[^a-z0-9.\s]", " ", text.lower())
    found = STRENGTH_RE.search(cleaned)
    strength = float(found.group(1)) if found else None

    name_part = STRENGTH_RE.sub(" ", cleaned)
    words = re.sub(r"[^a-z\s]", " ", name_part).split()
    return " ".join(w for w in words if w not in NOISE_WORDS), strength


def _strength_value(medicine: Medicine) -> float | None:
    found = NUMBER_RE.search(medicine.strength or "")
    return float(found.group()) if found else None


def _name_score(name: str, medicine: Medicine) -> float:
    """Best fuzzy score against the generic name and every brand name."""
    variants = [medicine.generic_name, *medicine.brand_names]
    return max(fuzz.WRatio(name, v.lower()) for v in variants)


def search_medicines(
    text: str, catalog: list[Medicine] | None = None, limit: int = 5
) -> list[MatchResult]:
    """Best matches first. Empty list when nothing is close enough."""
    catalog = get_catalog() if catalog is None else catalog
    name, strength = _split_query(text)
    if not name:
        return []

    results = []
    for medicine in catalog:
        score = _name_score(name, medicine)
        if score < MIN_NAME_SCORE:
            continue

        adjustment = 0
        medicine_strength = _strength_value(medicine)
        if strength is not None and medicine_strength is not None:
            adjustment = STRENGTH_BONUS if strength == medicine_strength else -STRENGTH_PENALTY

        confidence = max(0.0, min(1.0, (score + adjustment) / 100))
        results.append(MatchResult(medicine, confidence))

    # Highest confidence first; for ties show the smaller strength first.
    results.sort(key=lambda r: (-r.confidence, _strength_value(r.medicine) or 0))
    return results[:limit]


def match_medicine(text: str, catalog: list[Medicine] | None = None) -> MatchResult | None:
    """The single best match, or None if confidence is low."""
    results = search_medicines(text, catalog, limit=1)
    return results[0] if results else None
