# Limitations and known issues

Read these before quoting a number from `results.md`. Most are about the gap between what the website says and what a script can read.

## Finding the website

- **Top result only.** Google Places is asked for each restaurant's name and address and the first result is used. A wrong match is possible, and no match is also possible. For the final run the matches were not checked by hand, so `--include-unreviewed` was used. A hand check of a sample of matches is the way to put a number on the error.
- **Chains.** Locations of a brand share one crawl, so the result for the brand's site is copied to every location in the group. Places sometimes returns one store's page, not the main page.
- **No website is a result.** About 19% of the sample has no website in Places and about 2% only a social or listing page. These restaurants cannot be scored and show as Unknown.
- **Non-restaurants.** Some places that are not really restaurants pass the venue rules. The rules are in `raw_restaurant_data.md`.

## Reading the website

- **Blocked or failed crawls.** Sites that block crawlers in robots.txt (we follow it), rate-limit us (HTTP 429), or are broken are not read. They are counted, not retried. The sites that returned HTTP 429 (131 crawl groups) could be tried again later, more slowly, and might add some results.
- **Menus we cannot read.** Image-only menus, image-only PDFs, menus built by JavaScript after the browser step, and menus more than two clicks from the homepage are missed. Text inside embedded JSON in scripts is not scanned.
- **Thin pages give false zeros.** A score of 0 means a menu page was retrieved with no signals. In a check of the zeros, about half had under 3,000 characters of text, so some zeros are probably pages with no real menu text.
- **One page for a chain.** For a chain, the crawl may read one store's page and not the whole chain's site.

## Detecting allergen language

The detector counts patterns and cannot read context.

- **Negation.** "We are not gluten free" is counted as a gluten-free label. Other negations ("no nuts", "nothing here is nut free") are not handled either.
- **A lone "gluten free" item** on an otherwise silent menu counts as a tier 4 label.
- **`named_allergens` matches ingredient words**, so a dish named "shrimp tacos" counts. It does not mean the site gives allergen information.
- **Tier 1 is rarely visible.** The highest applicable tier wins, so a restaurant with allergy instructions and named allergens is scored 3. Use the signal counts for "mentions allergies" (368 restaurants, 8% of completed extractions), not the tier 1 count (5).
- **Pages are counted once, but repeats across pages remain.** Counts include repeated text. Use whether a signal appeared, not how many times.

The detector and score were frozen at version 1.6 for the final run so the two samples are comparable. Changes would need a new version and a full re-extraction (see `detector.md`).

## Sample and claims

- **Random sample of in-study restaurants only.** A restaurant needs a recent inspection to be in the study (24 month cutoff). Restaurants that are closed, new or unlisted are not represented.
- **Snapshot.** The inspection data is the Nov 10 2026 copy and the websites were crawled in December 2026. Sites change.
- **Website only.** The score does not reflect what a restaurant says in person, on a printed menu, or on delivery apps. `external_platform_found` marks restaurants whose menu is on an ordering platform we do not read.
- **Not a safety rating.** See `scoring.md`.
- **No uncertainty estimates yet.** The breakdowns in `results.md` are counts and shares. Small groups should not be over-read.

## Cost and repeatability

- Places lookups are billed after the first 1,000 per month. Responses are cached under the run folder, so keep the folder if you want to rerun without paying.
- Crawl time depends on the sites. The 6,000-restaurant run needed 3,866 crawl jobs with 16 workers. One slow site can take many minutes.
