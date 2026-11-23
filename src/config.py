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
MAX_LINKED_PAGES = 8     # most pages saved per restaurant, not counting the homepage
MAX_LINK_DEPTH = 2       # how many clicks from the homepage we follow (2 = a menu hub, then its menus)

# Link finder: a link is a candidate if its text or URL path contains one of these
MENU_WORDS = ["menu", "food", "drink", "allergen", "allergy", "dietary", "nutrition", "faq"]

# Broader internal sections that may contain menu pages one level deeper.
SECTION_WORDS = ["restaurant", "bakery", "dining", "food", "kitchen"]
MAX_SECTION_LINKS = 4  # limit broad section discovery from each page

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

# Allergen words that appear inside per-dish tags such as [Dairy, Egg, Gluten]
ALLERGEN_WORDS = (
    r"peanuts?|tree nuts?|nuts?|dairy|milk|eggs?|sesame|gluten|"
    r"wheat|soy|shellfish|fish"
)

# A square-bracket list with at least one allergen word in it.
BRACKETED_ALLERGEN_TAG = (
    rf"\[[^\]]{{0,80}}\b(?:{ALLERGEN_WORDS})\b[^\]]{{0,80}}\]"
)

# Allergen signal detector. These groups measure different kinds of evidence.
SIGNAL_PATTERNS = {
    "allergy_instructions": [
        r"tell your server",
        r"inform your server",
        r"let your server know",
        r"notify your server",
        r"please alert (?:your )?server",
    ],
    "allergen_disclosure": [
        r"allergy information",
        r"allergen(?:s)?\s*[:\-]",
        rf"\b(?:contains|may contain|made with|prepared with)\s+(?:the )?(?:{ALLERGEN_WORDS})\b",
        BRACKETED_ALLERGEN_TAG,
    ],
    "named_allergens": [
        r"\bpeanut",
        r"\btree nut",
        r"\bnuts?\b",
        r"\bdairy\b",
        r"\beggs?\b",
        r"\bsesame\b",
        r"\bgluten\b",
        r"\bsoy\b",
        r"\bshellfish\b",
        r"\bfish\b",
        r"\bwheat\b",
    ],
    "dish_markers": [
        r"\bGF\b",
        r"\bDF\b",
        r"\bV\b",
        r"gluten[- ]free",
        r"dairy[- ]free",
        r"vegan",
    ],
    "cross_contact": [
        r"cross[- ]contamination",
        r"cross[- ]contact",
        r"shared (fryer|kitchen|equipment)",
    ],
}

# These tags are uppercase on menus. Matching them case-insensitively
# would hit ordinary words.
CASE_SENSITIVE_PATTERNS = {r"\bGF\b", r"\bDF\b", r"\bV\b"}

# Plain-English names for reports
SIGNAL_LABELS = {
    "allergy_instructions": "Instructions to notify or ask staff",
    "allergen_disclosure": "Explicit allergen disclosures",
    "named_allergens": "Ingredient mentions of named allergens",
    "dish_markers": "Dietary labels (GF, DF, V, vegan...)",
    "cross_contact": "Cross-contact or cross-contamination warnings",
    "named_allergens": "Named allergens",
}