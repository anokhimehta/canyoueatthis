# Google Places random-sample pilot

Goal: a simple, baseline end-to-end run first (random sample -> Google Places website -> crawl -> extract -> results). We are not fixing every problem up front. This file lists what we saw and what to revisit once the baseline works.

Code: `src/places_sample_pilot.py` (how to run it is in the README).

## What we saw (seed 42, 100 restaurants, November 30, 2026)

Google's answers only. Accuracy is not known until `review.csv` is filled in by hand.

| Result | Count |
|---|---|
| Own site | 74 |
| No website listed | 24 |
| Social or listing page | 2 |
| No place found | 0 |
| API errors | 0 |

With 100 restaurants, the 24% with no website could really be anywhere from about 16% to 33%.

TODO: after reviewing, add the accuracy here (correct / wrong / unsure among the 76 that returned a link).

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

1. Fill in `review` in `review.csv`, then run `--score`.
2. Build the crawl table (`camis, name, url`) from the reviewed rows that are correct and have a crawlable site.
3. `python src/cli.py crawl --table ...`, then extract and summarize with a new `RUN_ID`.
4. Report the funnel: sampled -> website found -> correct -> crawled -> allergen language found.
