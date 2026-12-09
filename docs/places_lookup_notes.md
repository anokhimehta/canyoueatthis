# Google Places lookup notes: first baseline (100 restaurants, seed 42)

This is the record of the first end-to-end baseline (random sample, Google Places website, crawl, extract, results) on 100 restaurants. It lists what was seen at that stage. The final run is described in `run_log.md` and `results.md`, and the consolidated list of known issues is in `limitations.md`.

Code: `src/places_sample_pilot.py` (how to run it is in the README), `src/group_for_crawl.py` (one crawl per brand and website) and `src/join_results.py` (copies each group's result to its restaurants).

## What we saw (seed 42, 100 restaurants, November 30, 2026)

Google's answers first, then the hand review of the links.

| Result | Count |
|---|---|
| Own site | 74 |
| No website listed | 24 |
| Social or listing page | 2 |
| No place found | 0 |
| API errors | 0 |

With 100 restaurants, the 24% with no website could really be anywhere from about 16% to 33%.

Hand review of the 76 links (74 own site + 2 social/listing): 65 correct, 3 wrong, 8 unsure (dead page, blocked, or could not tell). Among the 68 we could decide, 65 are correct (96%). The 8 unsure ones could move that number either way.

## Baseline end-to-end result (run `random_100_v1`)

Crawl table built from the reviewed rows (`src/group_for_crawl.py`) and crawled with 8 workers. The pages were first extracted with detector 1.2, then re-extracted with detector 1.3 from the same saved pages (no re-crawl). The numbers below are from 1.3, with the 1.2 value in brackets where it is known.

In this sample every crawl group holds exactly one restaurant, so the group counts below are also restaurant counts, and `src/join_results.py` copies each result onto the same single restaurant. The per-restaurant table is `results.csv` in `data/processed/places_random_pilot/seed42_n100/`.

| Step | Count |
|---|---|
| Random sample | 100 |
| Google returned a link | 76 |
| Crawl groups | 63 |
| Homepage retrieved | 55 |
| Menu pages found | 43 |
| Explicit allergen language | 14 (12 under 1.2) |

Not retrieved (8): 5 rate limited (HTTP 429), 2 not found (404), 1 blocked by robots.txt. Of the 12 retrieved sites with no menu pages: 8 had no menu links on the homepage, 4 only pointed to an outside ordering platform.

"Explicit allergen language" means at least one match in `allergy_instructions`, `allergen_disclosure` or `cross_contact`: 14 of 55 retrieved sites (25%). Among the 43 sites with menu pages it is 13 (30%), so one site with explicit language had no menu pages found. Other signals across the 55: named allergens 34 (34 under 1.2), dish markers 26 (25 under 1.2), nothing at all 20 (20 under 1.2). Named allergens are mostly ingredient words in dish descriptions, so they are not counted as disclosure.

By category under 1.3, among the 55: allergy instructions 8, allergen disclosure 8, cross-contact 5. A site can match more than one, so these do not add up to 14.

### Spot check of the zeros

This check was done on the 1.2 results. We looked at 7 of the 20 sites with no signal at all, comparing the saved pages and the live site. Only 3 were real zeros. The last column is whether detector 1.3 changed the result for that site.

| Site | Real zero? | What the detector missed | Under 1.3 |
|---|---|---|---|
| Super Burrito | yes | nothing there | still zero |
| Teriyaki One | yes | nothing there | still zero |
| Sophie's Cuban Cuisine | yes (saved pages only, not checked live) | nothing there | still zero |
| La Piazza | no | "Please advise your server if you have ... allergies" (the instruction verbs do not include "advise") | still missed |
| Zeff's Pizzeria | borderline | order form asks "Have an allergy, dietary restriction, or special request?" | still zero |
| Papa John's | no | page data links to an "Allergen Guide" and a nutrition and allergen page, but the text is inside embedded JSON, not visible page text | still missed |
| Starbucks | no | an allergen disclaimer about shared equipment is inside embedded JSON, not visible page text | still missed |

So the explicit-language count is a lower bound under both versions, and recall is the weakest part of the baseline. Treat the numbers as "found at least" until the detector is checked against hand labels. Version 1.3 found more matches (14 instead of 12), but more matches does not by itself mean better accuracy.

## Detector observations

Each one comes from the spot check above. The status column is as of detector 1.3.

| Observation | Status under 1.3 |
|---|---|
| **Phrases are too narrow.** Allergy instructions only matched five fixed phrases about telling the server. | Partly addressed. 1.3 matches inform, tell, notify, alert and ask, with us, server, staff or team, in either order with allergy wording. Variants such as "advise your server" and "if you have an allergy" are still missed. |
| **Text inside embedded JSON is ignored.** Some sites (Starbucks, Papa John's) keep strings and links in script data, so it is never scanned. Decide whether it counts as disclosure. | Open. |
| **No signal for a link to an allergen guide or page.** A link labeled "Allergen Guide" is real disclosure but is not matched. | Open. |
| **HTTP 429 sites need a retry.** 5 of 63 groups were rate limited. A second pass later, slower or with a different request pattern, might recover some. | Open. |
| **One record can cover several businesses.** One restaurant record names Coco Bubble Tea, Crab House Time Square and Pronto Pasta and has one website, so one crawl result stands for all three. | Open. |
| **Chain pages may be store locators.** Starbucks and Papa John's returned location pages whose menu content is built in the browser, so a 0 may mean we did not see their allergen page. | Open. |
| **Non-restaurants still get crawled** (Boyce Technologies, Bessemer Trust Cafe's bank site, BMCC). Needs the scope rule. | Open. |

## Issues to look at later (not fixing now)

Bigger ones, roughly in the order they could hurt:

- **Website is the wrong place.** Seen in the name check: Happy Cuisine matched "Golden Bay Parkway", Gimgane matched "Food Gallery 32". Only the hand review says how often this happens.
- **No website at all (about 1 in 4).** Google cannot fix these. They need another source, or get reported as "no website found" in the funnel.
- **Chains and institutions.** Chains return a corporate or location page. Stands inside Citi Field, Fordham, BMCC and Midway Cinemas returned the institution's site, not a food page. Needs a rule (ties to the scope rule and `brand_key` work).
- **One brand can still be crawled several times (found in the chain test).** Groups are made from `brand_key` plus the website's main domain, so `dunkindonuts.com` and `locations.dunkindonuts.com` now group together. But names that differ in actual words get different keys: `dunkin`, `dunkin donuts` and `dunkin baskin robbins` are three groups, and the first two use the same website. At full scale that means a handful of crawls of one site, not one. A hand-made list merging known variants would fix it.
- **A group is crawled from one store's page (found in the chain test).** The crawl URL is the first member's Places link, which for chains is often one store's page with tracking parameters (`utm_source=...`), not the home page. For chains the home page is probably a better starting point. Check when the first chain crawl runs.
- **Non-restaurants in the data** (for example a cinema). Needs the scope rule.
- **Top result only.** If the right place was Google's second result we never see it.
- **Social pages can't be crawled for menus.** A single Instagram post (Giralda Bakery) is not a site.
- **Time at full scale.** The script waits 0.2 s between calls, about 90 minutes of waiting alone for 26,592 restaurants, plus the calls themselves. Run in chunks; the cache lets a restart resume.
- **Cost.** Not checked. The website field is probably in one of Google's higher-priced tiers. Check the current price and free allowance before a large run.
- **Google's terms on storing Places data.** Not checked. Read them before relying on the cache for the final dataset.

Smaller ones:

- `business_status` (permanently closed) was dropped to keep the request simple. It would help sanity-check the 24-month cutoff (see `raw_restaurant_data.md`).
- The 0.2 s pause and the sample size (100, seed 42) are untuned defaults.
- `review.csv` is hand-edited in a spreadsheet and has no dropdown. If that gets painful, write an Excel file with one.
- The 100-restaurant pilot dataset (`data/pilot_restaurants_100_ready.csv`) uses temporary IDs, not real CAMIS numbers, so its results do not join to the cleaned table yet.

## Next steps for the baseline

Done: reviewed the links, built the crawl table, crawled and extracted (`random_100_v1`), built the join step (`src/join_results.py`), re-extracted with detector 1.3, reported the funnel.

Still to do:

1. Hand-check more of the 20 no-signal sites so recall has a real number, not 3 of 7.
2. Decide which of the open detector observations to fix (variant phrases, allergen guide links, text in embedded JSON). After a detector change, re-run extract on `random_100_v1` (no re-crawl needed) and compare with the numbers above.
3. Retry the 429 sites.
4. Improve `summary` to report results (outcomes, discovery status, signal counts) and write a per-site results CSV. `results.csv` from the join step now covers the per-restaurant part.
5. Try the join step on a run where some groups hold several restaurants, such as the chain test set. In the random sample every group has one restaurant, so the copy step is not exercised.
