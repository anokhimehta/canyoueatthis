"""Settings shared by the crawler, link finder, and extractor.

Change a setting here and every script picks it up.
"""
from pathlib import Path

# Folders are relative to the project root, so scripts work from any directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
OUTCOMES_DIR = PROJECT_ROOT / "data" / "outcomes"

# Polite crawling
USER_AGENT = "NYU-BigData-AllergenStudy/0.1 (am16455@nyu.edu)"
DELAY_SECONDS = 2        # pause after each request
TIMEOUT_SECONDS = 15     # give up on a slow site
MAX_LINKED_PAGES = 5     # menu pages followed from a homepage

# Link finder: a link is a candidate if its text or URL path contains one of these
MENU_WORDS = ["menu", "food", "drink", "allergen", "allergy", "dietary", "nutrition", "faq"]

# Ordering, booking, and delivery sites. Recorded by name, never followed
PLATFORMS = {
    "resy.com": "resy",
    "opentable.com": "opentable",
    "tock.com": "tock",
    "toasttab.com": "toast",
    "squareup.com": "square",
    "square.site": "square",
    "chownow.com": "chownow",
    "doordash.com": "doordash",
    "grubhub.com": "grubhub",
    "ubereats.com": "ubereats",
    "seamless.com": "seamless",
}

# Social and review sites. Ignored completely
SOCIAL_DOMAINS = ["instagram.com", "facebook.com", "twitter.com", "x.com", "tiktok.com", "yelp.com"]

# Allergen signal detector. Patterns are regular expressions
SIGNAL_PATTERNS = {
    "generic_disclaimer": [r"tell your server", r"inform your server", r"allerg"],
    "named_allergens": [
        r"\bpeanut", r"\btree nut", r"\bnuts?\b", r"\bdairy\b", r"\begg",
        r"\bsesame\b", r"\bgluten\b", r"\bsoy\b", r"\bshellfish\b", r"\bfish\b", r"\bwheat\b",
    ],
    "dish_markers": [
        r"\bGF\b", r"\bDF\b", r"\bV\b", r"gluten[- ]free", r"dairy[- ]free", r"vegan",
    ],
    "cross_contact": [
        r"cross[- ]contamination", r"cross[- ]contact", r"shared (fryer|kitchen|equipment)",
    ],
}

# These tags are uppercase on menus. Matching them case-insensitively would hit ordinary words
CASE_SENSITIVE_PATTERNS = {r"\bGF\b", r"\bDF\b", r"\bV\b"}

# Plain-English names for reports
SIGNAL_LABELS = {
    "generic_disclaimer": "Mentions allergies / tells you to ask staff",
    "named_allergens": "Names specific allergens",
    "dish_markers": "Per-dish tags (GF, DF, V, vegan...)",
    "cross_contact": "Cross-contamination warning",
}
