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

# Direct allergen names, including specific nuts, fish and crustaceans.
ALLERGEN_TERMS = [
    r"milk", r"dairy", r"eggs?",
    r"fish", r"salmon", r"tuna", r"cod", r"anchov(?:y|ies)",
    r"tilapia", r"trout", r"halibut",
    r"shellfish", r"crustaceans?", r"shrimp", r"crabs?",
    r"lobsters?", r"prawns?", r"crayfish",
    r"tree[- ]nuts?", r"nuts?", r"almonds?", r"cashews?",
    r"walnuts?", r"pistachios?", r"pecans?", r"hazelnuts?",
    r"macadamias?", r"brazil[- ]nuts?",
    r"peanuts?", r"groundnuts?",
    r"wheat", r"soybeans?", r"soy", r"soya", r"sesame", r"gluten",
]

ALLERGEN_WORDS = "|".join(ALLERGEN_TERMS)

# Related ingredients: evidence of mentions, not verified allergen content.
INGREDIENT_TERMS = [
    # Dairy-related ingredients (lactose is not a milk protein allergen).
    r"whey", r"casein", r"curds?", r"yogh?urts?", r"cheese",
    r"cream", r"butter", r"ghee", r"paneer", r"buttermilk",
    r"kefir", r"parmesan", r"mozzarella", r"cheddar", r"ricotta", r"feta",
    # Wheat, soy, sesame and gluten-related ingredients.
    r"semolina", r"spelt", r"tofu", r"edamame", r"tempeh",
    r"tahini", r"barley", r"rye",
]

# The extractor must use the named capture group to suppress only the
# misleading ingredient match, not the entire phrase or original text.
INGREDIENT_EXCLUSIONS = [
    r"\b(?:oat|almond|soy|soya|coconut|rice|cashew|hemp|pea|"
    r"pistachio|hazelnut)[- ](?P<exclude>milk)\b",
    r"\b(?:peanut|almond|cashew|nut|cocoa|coconut|apple|sunflower)"
    r"[- ](?P<exclude>butter)\b",
    r"\b(?:coconut|oat|soy|almond|cashew)[- ](?P<exclude>cream)\b",
    r"\bbean[- ](?P<exclude>curds?)\b",
    r"\b(?:vegan|plant[- ]based|non[- ]dairy|dairy[- ]free)\s+"
    r"(?P<exclude>milk|cheese|cream|butter|yogh?urts?)\b",
]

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
        rf"\b(?:{term})\b"
        for term in ALLERGEN_TERMS + INGREDIENT_TERMS
    ],
    "allergen_labels": [
        r"\bGF\b",
        r"\bDF\b",
        r"\bgluten[- ]free\b",
        r"\bdairy[- ]free\b",
        r"\bmilk[- ]free\b",
        r"\begg[- ]free\b",
        r"\bfish[- ]free\b",
        r"\bshellfish[- ]free\b",
        r"\bcrustacean[- ]free\b",
        r"\bnut[- ]free\b",
        r"\btree[- ]nut[- ]free\b",
        r"\bpeanut[- ]free\b",
        r"\bwheat[- ]free\b",
        r"\bsoy[- ]free\b",
        r"\bsesame[- ]free\b",
    ],
    "dietary_labels": [
        r"(?<!&)\bV\b(?!&)",
        r"\bvegan\b",
        r"\bvegetarian\b",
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

# Supported abbreviated allergen and dietary labels.
ALLERGEN_TAG = r"(?:gf|df)o?"
DIETARY_TAG = r"(?:vg|v)o?"

# Combined pattern for identifying parenthesized label groups.
LABEL_TAG = rf"(?:{ALLERGEN_TAG}|{DIETARY_TAG})"

# Parentheses containing one or more allergen or dietary labels.
PARENTHESIZED_DIETARY_TAGS = (
    rf"\(\s*{LABEL_TAG}\*?"
    rf"(?:(?:\s*[,/]\s*|\s+){LABEL_TAG}\*?)*\s*\)"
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
    "named_allergens": "Named allergen mentions",
    "allergen_labels": "Allergen-specific labels (GF, DF, nut-free...)",
    "dietary_labels": "General dietary labels (V, VG, vegan...)",
    "cross_contact": "Cross-contact or cross-contamination warnings",
}

DATABASE_DIR = PROJECT_ROOT / "data" / "database"
DATABASE_PATH = DATABASE_DIR / "restaurants.db"

DETECTOR_VERSION = "1.6"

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

# Places that are in the inspection file but are not ordinary restaurants: schools and colleges,
# employee cafeterias, caterers, cinemas, stadiums and arenas. Nothing in the file marks them, so we
# match on the name (lowercase, whole words). A match sets exclude_reason to the rule's "reason".
# The first matching rule wins. Optional keys on a rule:
#   "unless":   a name that also matches this is NOT excluded (a real restaurant that happens to match)
#   "cuisines": the rule only applies to these cuisines
# Every restaurant that gets excluded this way is listed in excluded_venues_<date>.csv
# next to the cleaned table, so the rules can be checked by eye. Change them here and re-run clean.
CAFETERIA_CUISINES = ["American", "Other", "Coffee/Tea", "New American", "Continental", "Salads"]
VENUE_RULES = [
    {"reason": "school",
     "pattern": r"\b(?:school|p\.?s\.? ?\d+|elementary|preschool|pre-k|college(?! point)|university"
                r"|kindergarten|day ?care|montessori)\b",
     "unless": r"\buniversity club\b"},
    # Employee and executive dining, dining halls and commissaries are never restaurants.
    {"reason": "cafeteria",
     "pattern": r"\b(?:employee'?s?|staff|executive) (?:cafeteria|dining)\b|\bdining hall\b|\bcommissary\b"},
    # A bare "cafeteria" is a diner in Latin American and other ethnic cuisines, so those are kept.
    {"reason": "cafeteria", "pattern": r"\bcafeteria\b", "cuisines": CAFETERIA_CUISINES},
    {"reason": "cinema", "pattern": r"\b(?:cinemas?|amc|regal|cinepolis|imax)\b"},
    {"reason": "stadium_arena",
     "pattern": r"^madison square garden|\b(?:stadium|arena|ballpark|citi field|metlife|barclays)\b",
     "unless": r"\bstadium deli\b"},
    # Catering only: a name that also says restaurant, cafe, deli, bakery and so on is kept.
    {"reason": "caterer",
     "pattern": r"\b(?:catering|caterers?)\b",
     "unless": r"\b(?:restaurant|cafe|diner|deli|bakery|pizza|pizzeria|grill|bar|bistro|sweets|takeout"
               r"|bbq|buffet|noodle|bagel|coffee)\b"},
]
VENUE_REASONS = sorted({rule["reason"] for rule in VENUE_RULES})
