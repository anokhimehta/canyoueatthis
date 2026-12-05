# Google Places random-sample pilot

Goal: a simple, baseline end-to-end run first (random sample -> Google Places website -> crawl -> extract -> results). We are not fixing every problem up front. This file lists what we saw and what to revisit once the baseline works.

Code: `src/places_sample_pilot.py` (how to run it is in the README).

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

Crawl table built from the reviewed rows (`src/group_for_crawl.py`), crawled with 8 workers, extracted with detector 1.2. Counts after the crawl step are crawl groups (one per brand + main domain), not restaurants, because the join step that copies a group's result to every location is not built yet.

| Step | Count |
|---|---|
| Random sample | 100 |
| Google returned a link | 76 |
| Crawl groups | 63 |
| Homepage retrieved | 55 |
| Menu pages found | 43 |
| Explicit allergen language | 12 |

Not retrieved (8): 5 rate limited (HTTP 429), 2 not found (404), 1 blocked by robots.txt. Of the 12 retrieved sites with no menu pages: 8 had no menu links on the homepage, 4 only pointed to an outside ordering platform.

"Explicit allergen language" means at least one match in `allergy_instructions`, `allergen_disclosure` or `cross_contact`: 12 of 55 retrieved sites (22%), 12 of 43 with menu pages (28%). Other signals across the 55: named allergens 34, dish markers 25, nothing at all 20. Named allergens are mostly ingredient words in dish descriptions, so they are not counted as disclosure.

### Spot check of the zeros

We looked at 7 of the 20 sites with no signal at all, comparing the saved pages and the live site. Only 3 were real zeros.

| Site | Real zero? | What the detector missed |
|---|---|---|
| Super Burrito | yes | nothing there |
| Teriyaki One | yes | nothing there |
| Sophie's Cuban Cuisine | yes (saved pages only, not checked live) | nothing there |
| La Piazza | no | "Please advise your server if you have ... allergies" (we only match "tell/inform/let ... your server") |
| Zeff's Pizzeria | borderline | order form asks "Have an allergy, dietary restriction, or special request?" |
| Papa John's | no | page data links to an "Allergen Guide" and a nutrition and allergen page, but the text is inside embedded JSON, not visible page text |
| Starbucks | no | an allergen disclaimer about shared equipment is inside embedded JSON, not visible page text |

So the 12 is a lower bound under detector 1.2, and recall is the weakest part of the baseline. Treat the numbers as "found at least" until the detector is checked against hand labels.

## Detector observations to share with Lava

The detector is Lava's area, so these are notes for her, not changes we are making. Each one comes from the spot check above.

- **Phrases are too narrow.** Allergy instructions only match five fixed phrases about telling the server. Variants like "advise your server", "ask your server", "if you have an allergy" are missed.
- **Text inside embedded JSON is ignored.** Some sites (Starbucks, Papa John's) keep strings and links in script data. That text is not visible page text, so it is never scanned. Decide whether it counts as disclosure.
- **No signal for a link to an allergen guide or page.** A link labeled "Allergen Guide" is real disclosure but is not matched.
- **HTTP 429 sites need a retry.** 5 of 63 groups were rate limited. A second pass later, slower or with a different request pattern, might recover some.
- **One site can cover several businesses.** The Coco Bubble Tea / Crab House Time Square / Pronto Pasta group shares one website, so one crawl result stands for three different restaurants.
- **Chain pages may be store locators.** Starbucks and Papa John's returned location pages whose menu content is built in the browser, so a 0 may mean we did not see their allergen page.
- **Non-restaurants still get crawled** (Boyce Technologies, Bessemer Trust Cafe's bank site, BMCC). Needs the scope rule.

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

- `business_status` (permanently closed) was dropped to keep the request simple. It would help sanity-check the 24-month cutoff (see `docs/raw_restaurant_data.md`).
- The 0.2 s pause and the sample size (100, seed 42) are untuned defaults.
- `review.csv` is hand-edited in a spreadsheet and has no dropdown. If that gets painful, write an Excel file with one.
- Lava's 100-restaurant pilot uses temporary IDs, not real CAMIS numbers, so its results do not join to the cleaned table yet.

## Next steps for the baseline

Done: reviewed the links, built the crawl table, crawled and extracted (`random_100_v1`), reported the funnel.

Still to do:

1. Build the join step: copy each group's result to every restaurant in the group (by `rep_camis`).
2. Share the detector observations (and the spot-check table) with Lava. When her detector changes land, re-run extract on `random_100_v1` (no re-crawl needed) and compare with the numbers above.
3. Hand-check more of the no-signal sites so recall has a real number, not 3 of 7.
4. Retry the 429 sites.
5. Improve `summary` to report results (outcomes, discovery status, signal counts) and write a per-site results CSV.
