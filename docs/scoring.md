# Allergen Information Score

The score describes how much allergen-related information a restaurant publishes on its own website, as found automatically. It is calculated once, in `src/scoring.py`, by `src/join_results.py`, and written to `results.csv` as `allergen_information_score`. The map reads that column and does not recalculate it. Tier names and colours are in `src/tiers.py`.

**It is not a safety rating.** A high score means the website says more about allergens. It does not mean the food is safe for anyone with an allergy, and a low score does not mean it is unsafe. Always tell the restaurant about an allergy and confirm with them.

## Tiers

The highest tier that applies wins.

| Score | Tier (map label) | What puts a restaurant there |
|---|---|---|
| 4 | Explicit allergen disclosure | `allergen_disclosure` (direct statements of which allergens are present) or `allergen_labels` (labels such as gluten-free, nut-free, GF, DF) |
| 3 | Ingredient information | `named_allergens` (common allergens named in dishes, such as milk or peanuts) |
| 2 | Indirect labels | `dietary_labels` (general labels such as vegan or vegetarian) |
| 1 | Allergy awareness | `allergy_instructions` (tell staff about allergies) or `cross_contact` (cross-contact warnings) |
| 0 | No allergen info detected | A menu page was retrieved and none of the signals above were found |
| blank (N/A on `results.csv`, Unknown on the map) | Unknown | Not enough information to score. See below |

## When a restaurant has no score

A restaurant is left blank when any of these is true:

- no website was found, or only a social, listing or ordering page was returned
- the crawl failed or was blocked (robots.txt, HTTP errors, broken site)
- the extraction was not evaluated (no readable text)
- a website was read, but no menu page was retrieved and no signal was detected

A blank score means we could not evaluate the restaurant. It does not mean the restaurant publishes no allergen information. On the map, each Unknown restaurant shows the reason.

## Things to know when reading the score

- **Tiers are ordered by how explicit the information is, and the highest applicable one is shown.** A restaurant that tells guests to notify staff about allergies and also names common allergens in its dishes is scored 3, not 1. In the final run only 5 of 7,000 restaurants ended at tier 1, while 368 of the 4,849 restaurants with a completed extraction have allergy instructions. Use the signal counts when the question is "how many restaurants mention allergies".
- **Tier 3 counts ingredient words.** `named_allergens` matches words like milk, egg or peanut in dish descriptions. It does not mean the site states allergen information.
- **Tier 4 includes labels.** A restaurant reaches tier 4 through an allergen label such as GF even without a direct allergen statement. In the final run, most tier 4 restaurants got there through labels only. Reporting `allergen_disclosure` and `allergen_labels` separately avoids overstating it.
- **Score 0 depends on the menu being read.** It is assigned when a menu candidate page was retrieved, but a short or script-built page can be retrieved without any menu text. See `limitations.md`.
- **Changing the detector changes scores.** `join_results.py` only uses extraction results that match the current `DETECTOR_VERSION`, so after a detector change run the extract step again before joining. See `detector.md`.
