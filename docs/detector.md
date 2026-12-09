# Allergen detector

The detector reads the text of a restaurant's saved pages and counts matches for six groups of allergen-related language. It lives in `src/extract.py`, and the patterns are in `SIGNAL_PATTERNS` in `src/config.py`. It counts patterns in text. It does not understand meaning, so every group is a signal to be read with its limits in mind.

## Where the text comes from

- Visible text of each saved HTML page (scripts, styles and `noscript` are removed).
- Text from saved PDF menus, read with pypdf. Image-only PDFs have no text and are reported as unreadable. Encrypted (AES) PDFs need the `cryptography` package, which is in `requirements.txt`.
- Each page's text is hashed. Exact duplicate pages are recorded and not counted again in the restaurant-wide totals.
- Text inside embedded JSON in a page's scripts is not scanned (see `limitations.md`).

## Signal groups

| Group | What it counts | Example |
|---|---|---|
| `allergy_instructions` | Guidance to tell or ask staff about allergies, or allergy questions asked of the customer | "Please inform your server of any food allergies" |
| `allergen_disclosure` | Direct statements that name which allergens a dish or the kitchen contains | "Contains peanuts and tree nuts", or a bracketed tag like `[Dairy, Egg]` after a dish |
| `named_allergens` | Common allergens named anywhere in the text, including dish names and ingredients | "milk", "shrimp", "walnuts" |
| `allergen_labels` | Allergen-specific labels and tags | "gluten-free", "nut-free", GF, DF, `(gf)` |
| `dietary_labels` | General dietary labels that speak to allergens only indirectly | "vegan", "vegetarian", V, VG |
| `cross_contact` | Cross-contact or cross-contamination warnings, and statements that an allergen-free environment cannot be guaranteed | "Prepared in a facility that also processes nuts" |

How these feed the score is in `scoring.md`.

Things to keep in mind:

- A named allergen on a menu does not mean the restaurant discloses allergen information. The groups are tracked separately for that reason.
- `named_allergens` matches words in dish names and ingredient lists. Some words are excluded where they are probably something else (for example "eggplant" is not counted as "egg").
- Short per-dish tags such as `(v)` and `(gf*)` are counted as labels (`dietary_labels` or `allergen_labels`, depending on the tag). Bracketed allergen tags such as `[Dairy, Egg, Gluten]` count as `allergen_disclosure`.
- Counts can include repeated information within or across pages. Use whether a group fired (count above 0), more than the size of the count.

## Extraction status

Each restaurant's extraction has a status:

- `completed`: readable website content was extracted and evaluated.
- `not_evaluated`: no readable content was available. The reason is recorded (for example `blocked_by_robots`, `http_429`, `site_broken`, `no_readable_text`).
- `error`: an unexpected error occurred during extraction.

A restaurant with no detected signals is different from a restaurant that could not be evaluated. A completed extraction also does not guarantee that the food menu itself was retrieved.

## Versioning

The detector version is `DETECTOR_VERSION` in `src/config.py` (currently `1.6`). Each extraction records the version it used, and `join_results.py` only uses extraction results that match the current version.

### Version history

| Version | Changes |
|---|---|
| 1.0 | Initial implementation of the five allergen signal categories. |
| 1.1 | Refined explicit allergen disclosure patterns and reduced false positives from dietary labels. |
| 1.2 | Added detection of warnings about restaurants being unable to provide or guarantee an allergen-free environment. |
| 1.3 | Expanded allergy instruction detection and dietary labels, including lowercase and mixed-case abbreviations, combined tags, footnote markers, modification options, and additional dietary terms. Improved word boundaries to reduce false positives. |
| 1.4 to 1.6 | Expanded allergy instruction and cross-contact detection, and split allergen-specific labels (gluten-free, nut-free, GF, DF) from general dietary labels, which gave the six groups above. These versions were not recorded one by one; the commits from 2026-12-05 to 2026-12-07 hold the detail. Version 1.6 is the one used for every result in the final run. |

Add a row for every change from now on.

### Updating the detector

Whenever a change affects how allergen signals are detected or counted:

1. Update the relevant detection patterns or extraction logic.
2. Add or update regression tests.
3. Run the automated test suite.
4. Increment `DETECTOR_VERSION` in `src/config.py`.
5. Re-run extraction on previously saved data and compare the results.
6. Update the version history above and record the date and results of the check in `validation.md`.

Changes to documentation, crawling performance, or database storage that do not affect signal detection do not need a new version. Websites do not need to be crawled again after a detector change, because extraction reads the saved pages.
