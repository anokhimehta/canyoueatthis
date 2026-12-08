"""PROVISIONAL tiers for the map. The final tiers are still being agreed with Lava.

Everything that may change lives in this file: the tier list (order, wording, colour) and the rule
that puts a restaurant in a tier. The map script only reads TIERS and assign_tier(), so changing the
tiers later means editing this file and re-running build_map.py.

Rule (the highest tier that applies wins):
  unknown        no website, crawl failed or blocked, extraction not_evaluated, or no readable text
  nothing_found  readable text with zero signals in every group
  some_labeling  named_allergens or dish_markers only
  allergy_aware  allergy_instructions or cross_contact
  explicit       allergen_disclosure

This is a description of what a restaurant publishes online. It is not a safety rating.
"""

# Order matters: lowest to highest. Colours are one teal hue from light to dark, with cool grey for unknown.
# Teal, not green: green would read as "safe", which this map cannot claim.
TIERS = [
    {"key": "unknown", "label": "Unknown", "color": "#aab7ba",
     "description": "We could not read this restaurant's website or menu, so we cannot say anything about it."},
    {"key": "nothing_found", "label": "Nothing found", "color": "#e3f2ee",
     "description": "We read the website and found no allergen-related information."},
    {"key": "some_labeling", "label": "Some labeling", "color": "#a8d9cc",
     "description": "The website uses dietary labels (like gluten-free or vegan) or names common allergens in dishes."},
    {"key": "allergy_aware", "label": "Allergy-aware", "color": "#4fb3a0",
     "description": "The website tells guests to ask staff about allergies or warns about cross-contact."},
    {"key": "explicit", "label": "Explicit", "color": "#17756f",
     "description": "The website states which allergens are in its dishes."},
]

TIER_KEYS = [tier["key"] for tier in TIERS]

# Plain-English names for the five signal groups, shown on the detail card.
SIGNAL_NAMES = {
    "allergy_instructions": "Tells guests to ask staff about allergies",
    "allergen_disclosure": "States which allergens are in dishes",
    "named_allergens": "Names common allergens",
    "dish_markers": "Dietary labels (gluten-free, vegan, ...)",
    "cross_contact": "Cross-contact warning",
}


def count(row: dict, group: str) -> int:
    """A signal count from a results.csv row. Blank (not evaluated) counts as 0."""
    value = (row.get(group) or "").strip()
    return int(value) if value.isdigit() else 0


def is_readable(row: dict) -> bool:
    """True when the crawl was extracted and left some readable text."""
    text_length = (row.get("unique_text_length") or "").strip()
    return row.get("extraction_status") == "completed" and text_length.isdigit() and int(text_length) > 0


def assign_tier(row: dict) -> str:
    """The tier key for one results.csv row."""
    if not is_readable(row):
        return "unknown"
    if count(row, "allergen_disclosure"):
        return "explicit"
    if count(row, "allergy_instructions") or count(row, "cross_contact"):
        return "allergy_aware"
    if count(row, "named_allergens") or count(row, "dish_markers"):
        return "some_labeling"
    return "nothing_found"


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
    """One sentence on why a restaurant is Unknown. Empty when it is not Unknown."""
    if is_readable(row):
        return ""
    status = (row.get("status") or "").strip()
    if status in UNKNOWN_REASONS:
        return UNKNOWN_REASONS[status]
    if row.get("crawl_outcome") == "blocked_by_robots":
        return "The restaurant's website does not allow automated reading."
    if status == "eligible":
        return "We could not read this restaurant's website or menu."
    return "This restaurant has not been checked yet."
