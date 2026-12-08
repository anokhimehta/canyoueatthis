"""Map tiers. Each tier is one value of the Allergen Information Score (src/scoring.py).

The score is calculated once, by join_results.py, and written to results.csv as
allergen_information_score. The map only reads that column, so the score has a single definition.
This file holds what the map adds on top: the tier list (order, wording, colour), the plain-English
signal names for the detail card, and the reason shown for Unknown restaurants.

  score  tier           what puts a restaurant there (the highest that applies wins)
  blank  unknown        no score: no website, crawl failed or blocked, extraction not evaluated,
                        or a website was read but no menu was found and no signals were detected
  0      score_0        menu read, no allergen-related information detected
  1      score_1        allergy_instructions or cross_contact
  2      score_2        indirect labels: dietary_labels (vegan, vegetarian, ...)
  3      score_3        ingredient information: named_allergens
  4      score_4        explicit allergen disclosure: allergen_disclosure or allergen_labels (gluten-free, nut-free, ...)

This is a description of what a restaurant publishes online. It is not a safety rating.
"""

# Order matters: lowest to highest. Colours run from light to dark along a single porcelain to ink blue ramp (the
# lightness steps carry the order); a soft neutral grey
# marks Unknown so it recedes and reads as a different kind of answer.
# Light to dark means less to more information on the website. It does not mean worse to better, and the
# map never uses green, which would read as "safe".
TIERS = [
    {"key": "unknown", "label": "Unknown", "color": "#aab7ba",
     "description": "We were unable to evaluate this restaurant's website or menu, so we cannot say anything about it."},
    {"key": "score_0", "label": "0: No allergen info detected", "color": "#f0f4ef",
     "description": "We read the website and its menu and detected no allergen-related information."},
    {"key": "score_1", "label": "1: Allergy awareness", "color": "#b4cded",
     "description": "The website tells guests to notify staff about allergies or warns about cross-contact."},
    {"key": "score_2", "label": "2: Indirect labels", "color": "#748baa",
     "description": "The website uses dietary labels, such as vegan or vegetarian, which speak to allergens only indirectly."},
    {"key": "score_3", "label": "3: Ingredient information", "color": "#344966",
     "description": "The website gives ingredient information by naming common allergens, such as milk or peanuts, in its dishes."},
    {"key": "score_4", "label": "4: Explicit allergen disclosure", "color": "#0d1821",
     "description": "The website states which allergens are present, or labels dishes for specific "
                    "allergens, such as gluten-free or nut-free."},
]

TIER_KEYS = [tier["key"] for tier in TIERS]

# The tier for each score the pipeline can write.
SCORE_TIERS = {0: "score_0", 1: "score_1", 2: "score_2", 3: "score_3", 4: "score_4"}

# Plain-English names for the six signal groups, shown on the detail card.
SIGNAL_NAMES = {
    "allergy_instructions": "Tells guests to ask staff about allergies",
    "allergen_disclosure": "States which allergens are in dishes",
    "named_allergens": "Names common allergens",
    "allergen_labels": "Allergen-specific labels (gluten-free, nut-free, ...)",
    "dietary_labels": "General dietary labels (vegan, vegetarian, ...)",
    "cross_contact": "Cross-contact warning",
}


def count(row: dict, group: str) -> int:
    """A signal count from a results.csv row. Blank (not evaluated) counts as 0."""
    value = (row.get(group) or "").strip()
    return int(value) if value.isdigit() else 0


def score_of(row: dict) -> int | None:
    """The Allergen Information Score from a results.csv row, or None when it is blank or not 0 to 4."""
    value = str(row.get("allergen_information_score") or "").strip()
    return int(value) if value.isdigit() and int(value) in SCORE_TIERS else None


def assign_tier(row: dict) -> str:
    """The tier key for one results.csv row. It comes from the score, never from the signal counts."""
    score = score_of(row)
    return "unknown" if score is None else SCORE_TIERS[score]


def signals_found(row: dict) -> list:
    """Names of the signal groups that fired, in the order of SIGNAL_NAMES."""
    return [SIGNAL_NAMES[group] for group in SIGNAL_NAMES if count(row, group)]


# Why a restaurant is Unknown, in words a visitor can read.
UNKNOWN_REASONS = {
    "no_website": "We could not find a website for this restaurant.",
    "not_own_site": "We only found a listing or social media page, not the restaurant's own site.",
    "review_wrong": "We could not confirm which website belongs to this restaurant.",
    "review_unsure": "We could not confirm which website belongs to this restaurant.",
}


def unknown_reason(row: dict) -> str:
    """One sentence on why a restaurant is Unknown. Empty when it has a score."""
    if score_of(row) is not None:
        return ""
    status = (row.get("status") or "").strip()
    if status in UNKNOWN_REASONS:
        return UNKNOWN_REASONS[status]
    if row.get("crawl_outcome") == "blocked_by_robots":
        return "The restaurant's website does not allow automated reading."
    if row.get("extraction_status") == "completed":
        return "We read this restaurant's website but could not find a menu."
    if status == "eligible":
        return "We could not read this restaurant's website or menu."
    return "This restaurant has not been checked yet."
