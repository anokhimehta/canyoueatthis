"""Settings shared by the crawler, link finder, and extractor.

Change a setting here and every script picks it up.
"""
from pathlib import Path

# Folders are relative to the project root, so scripts work from any directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent

RUN_ID = "pilot_2026-11-24"

RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
RAW_DIR = RAW_DATA_DIR / RUN_ID
OUTCOMES_DIR = PROJECT_ROOT / "data" / "outcomes" / RUN_ID
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed" / RUN_ID
CLEANED_DIR = PROJECT_ROOT / "data" / "cleaned"

# Polite crawling
USER_AGENT = "NYU-BigData-AllergenStudy/0.1 (am16455@nyu.edu)"
DELAY_SECONDS = 2        # pause after each request
TIMEOUT_SECONDS = 15     # give up on a slow site

# Headless browser (src/render.py), used when a menu is built by JavaScript
RENDER_TIMEOUT_MS = 30000        # give up if the page itself will not load
RENDER_IDLE_TIMEOUT_MS = 8000    # how long to wait for scripts to go quiet
RENDER_SETTLE_MS = 1500          # extra pause after that, for late-loading dishes
RENDER_MAX_TABS = 10             # most in-page tabs (Dinner, Lunch, ...) clicked per page
RENDER_TAB_PAUSE_MS = 500        # pause after each click so the dishes can appear
# Cookie pop-ups are noise: remove them before reading the page
CONSENT_BANNER_SELECTORS = ["#CybotCookiebotDialog", "#onetrust-consent-sdk"]

# Automatic rendering: a normal crawl is re-done in the browser when a page looks like an empty shell
RENDER_THIN_TEXT_CHARS = 500     # a page with less readable text than this ...
RENDER_THIN_MIN_SCRIPTS = 3      # ... and at least this many scripts probably builds itself with JavaScript
RENDER_EMPTY_PANEL_CHARS = 40    # a tab panel with less text than this counts as empty
RENDER_ENOUGH_TEXT_CHARS = 3000  # a thin page is ignored when the saved pages together have this much text
RENDER_MIN_GAIN_CHARS = 500      # the browser "helped" if it found at least this much more text ...
RENDER_MIN_GAIN_RATIO = 1.25     # ... and at least this many times as much
MAX_LINKED_PAGES = 8     # most pages saved per restaurant, not counting the homepage
MAX_ADDRESSES_TRIED = 14  # most addresses requested per restaurant, saved or not (guessed paths that 404 count here)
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
        # Instruction followed by allergy-related wording
        r"\b(?:(?:inform|tell|notify|alert|ask|advise)\s+"
        r"(?:us|(?:(?:your|our|the)\s+)?(?:server|staff|team))"
        r"|let\s+(?:us|(?:(?:your|our|the)\s+)?"
        r"(?:server|staff|team))\s+know)"
        r"\b[^.!?]{0,100}\ballerg(?:y|ies|ens?|ic)\b",

        # Allergy-related wording followed by an instruction
        r"\ballerg(?:y|ies|ens?|ic)\b[^.!?]{0,100}"
        r"\b(?:(?:inform|tell|notify|alert|ask|advise)\s+"
        r"(?:us|(?:(?:your|our|the)\s+)?(?:server|staff|team))"
        r"|let\s+(?:us|(?:(?:your|our|the)\s+)?"
        r"(?:server|staff|team))\s+know)\b",

        # Customer-facing allergy questions
        r"\b(?:do you\s+)?have\s+"
        r"(?:(?:an?|any)\s+)?(?:food\s+)?"
        r"allerg(?:y|ies)\s*\?",

        # Requests to provide allergy information
        r"\b(?:please\s+)?(?:specify|list|indicate|disclose)\s+"
        r"(?:(?:any|your)\s+)?(?:food\s+)?"
        r"allerg(?:y|ies|ens?)\b",

        # Directing customers to ingredients or packaging for allergen information
        r"\b(?:see|check|read|review|consult|refer\s+to)\s+"
        r"[^.!?]{0,80}\b(?:ingredients?|packages?|packaging|labels?)\b"
        r"[^.!?]{0,80}\ballerg(?:y|ies|ens?|ic)\b",

        # Directing customers to allergy-specific information
        r"\b(?:see|check|read|review|consult|refer\s+to)\s+"
        r"(?:(?:our|the|your)\s+)?(?:food\s+)?"
        r"allerg(?:y|en|ens)\s+"
        r"(?:information|statements?|details|guides?|lists?|menus?)\b",
    ],
    "allergen_disclosure": [
        r"allergen(?:s)?\s*[:\-]",
        rf"\b(?:contains|may contain)\s+(?:the )?(?:{ALLERGEN_WORDS})\b",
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
        r"(?<!&)\bV\b(?!&)",
        r"\bgluten[- ]free\b",
        r"\bdairy[- ]free\b",
        r"\bvegan\b",
        r"\bvegetarian\b",
        r"\bnut[- ]free\b",
        r"\bsoy[- ]free\b",
        r"\begg[- ]free\b",
    ],
    "cross_contact": [
        r"cross[- ]contamination",
        r"cross[- ]contact",
        # Shared facilities followed by allergy-related context
        rf"\bshared\s+(?:fryers?|kitchens?|equipment)\b"
        rf"[^.!?]{{0,100}}\b"
        rf"(?:allerg(?:y|ies|ens?|enic|ic)|{ALLERGEN_WORDS})\b",

        # Allergy-related context followed by shared facilities
        rf"\b(?:allerg(?:y|ies|ens?|enic|ic)|{ALLERGEN_WORDS})\b"
        rf"[^.!?]{{0,100}}"
        rf"\bshared\s+(?:fryers?|kitchens?|equipment)\b",
        r"cannot (?:provide|guarantee) an? allergen[- ]free environment",

        # Products made or stored in facilities handling allergens
        r"\b(?:produced|manufactured|processed|made|prepared|stored)"
        r"(?:\s*/\s*(?:produced|manufactured|processed|made|prepared|stored))?"
        r"\s+in\s+(?:a|the)\s+(?:same\s+)?facility\s+"
        r"(?:that\s+)?(?:also\s+)?"
        r"(?:handles|processes|uses|utilizes|contains)\s+"
        rf"(?:(?:that|the|these)\s+)?"
        rf"(?:allergens?|{ALLERGEN_WORDS})\b",

        # Shared production lines
        r"\b(?:produced|manufactured|processed|made|prepared)"
        r"\s+on\s+(?:the\s+)?same\s+production\s+lines?\b",
        rf"\bshared\s+(?:fryers?|kitchens?|equipment)\b"
        rf"[^.!?]{{0,100}}\.\s*"
        rf"(?:we\s+)?cannot\s+guarantee\b"
        rf"[^.!?]{{0,150}}\b(?:allergens?|{ALLERGEN_WORDS})\b"
    ],
}

# Supported abbreviated dietary labels and modification options.
DIETARY_TAG = r"(?:gf|df|vg|v)o?"

# Parentheses containing one or more dietary labels.
PARENTHESIZED_DIETARY_TAGS = (
    rf"\(\s*{DIETARY_TAG}\*?"
    rf"(?:(?:\s*[,/]\s*|\s+){DIETARY_TAG}\*?)*\s*\)"
)

# These tags are uppercase on menus. Matching them case-insensitively
# would hit ordinary words.
CASE_SENSITIVE_PATTERNS = {
    r"\bGF\b",
    r"\bDF\b",
    r"(?<!&)\bV\b(?!&)",
}

# Plain-English names for reports
SIGNAL_LABELS = {
    "allergy_instructions": "Allergy instructions and customer guidance",
    "allergen_disclosure": "Explicit allergen disclosures",
    "named_allergens": "Ingredient mentions of named allergens",
    "dish_markers": "Dietary labels (GF, DF, V, vegan...)",
    "cross_contact": "Cross-contact or cross-contamination warnings",
}

DATABASE_DIR = PROJECT_ROOT / "data" / "database"
DATABASE_PATH = DATABASE_DIR / "restaurants.db"


DETECTOR_VERSION = "1.5"

# Cleaning the raw inspection file (src/clean.py)
RAW_INSPECTION_GLOB = "DOHMH_New_York_City_Restaurant_Inspection_Results_*.csv"
RAW_DATE_FORMAT = "%m/%d/%Y"       # how inspection dates are written in the raw file
NOT_INSPECTED_YEAR = 1900          # 1900-01-01 is the file's "not inspected yet" placeholder
MAX_UNREADABLE_DATE_SHARE = 0.01   # stop if more than this share of dates cannot be read

# "Too old" cutoff: a restaurant whose latest real inspection is older than this many months
# (counted back from the date of the raw file) is probably closed. Set to None for no cutoff.
# Routine inspections are about a year apart (95% within 21 months), so 24 months keeps
# open restaurants that are just overdue. Change it here and re-run: python src/cli.py clean
INSPECTION_CUTOFF_MONTHS = 24
