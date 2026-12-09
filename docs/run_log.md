# Run log

What was run, in what order, and how long it took. The first run (1,000 restaurants, seed 7) came first and was used to check the pipeline. The second (6,000 new restaurants, seed 8) is the final collection run. The two are merged for the analysis (see the end of this file). The step-by-step commands are in the README.

## Run 1: 1,000 restaurants (seed 7, run ID `random_1000_v1`)

sample.csv is the list of the 1,000 randomly chosen restaurants.
- holds only fields copied from cleaned DOHMH table, such as the restaurant ID (camis), name, address, borough, and zip

review.csv does 2 jobs
- handoff from Places to crawler
- used for any manual review by hand for checking the links that google places returned

## Step 1
python src/places_sample_pilot.py --n 1000 --seed 7 --lookup --limit 50
- draws the sample (1000 in this case)
- takes the first 50 and looks them up on Google Places
- writes review.csv 
Results: the 50 test came back healthy (39 own site, 9 none, 1 social, 1 no result)

## Step 2
time python src/places_sample_pilot.py --n 1000 --seed 7 --lookup
- runs the full Places lookup for 1,000 sample
- time just reports how long it took, which was 10:02
- For each restaurant it sends Google Places a Text Search with the name, address, borough and zip, and takes the top result
- saves each answer in the cache folder, so a rerun doesn't pay again
- writes review.csv with one row per restaurant (what Google found, the website, and its type)
Result: 805 own site, 174 none, 16 social or listing, 3 ordering or booking, 2 no result. There were no API errors

## Step 3
python src/group_for_crawl.py --n 1000 --seed 7 --include-unreviewed
- reads review.csv and writes crawl_table.csv
- Restaurants that share a brand and website are combined into one crawl group, so a chain's site is crawled once
- also marks which restaurants won't be crawled
Results: 805 can be crawled, in 730 crawl jobs. 97 restaurants share a crawl, which saves 75 crawls. 176 have no website and 19 aren't on their own site. Name variants split some chains into extra groups (Starbucks in 2 groups, Dunkin in 3).

## Step 4
time caffeinate -i python src/cli.py crawl --table data/processed/places_random_pilot/seed7_n1000/crawl_table.csv --run-id random_1000_v1 --workers 8
- visits each restaurant's website once and saves the pages to disk
- For each of the 730 crawl jobs, it:
1. Downloads the homepage, checking robots.txt first and waiting politely between requests.
2. Looks through the homepage's links for pages that look like menu or allergen pages.
3. Downloads those menu pages as well.
4. Saves the raw pages and records the outcome in the database (data/database/restaurants.db) under the run ID.
   
Results: it took 34:37, with 730 crawled and 0 failed. The outcomes were 647 ok, 22 blocked by robots, 18 404s, 17 rate limited (429), 15 broken sites, 9 403s and 2 500s

## Crawl speed: 8 versus 16 workers

The same 730 crawl jobs were crawled twice with identical settings, once with 8 workers (random_1000_v1) and once with 16 (random_1000_w16).

| | 8 workers | 16 workers |
|---|---|---|
| Total time | 34:37 | 25:27 |
| ok | 647 | 648 |
| blocked_by_robots | 22 | 22 |
| http_404 | 18 | 18 |
| http_429 | 17 | 17 |
| http_403 | 9 | 9 |
| http_500 | 2 | 2 |
| site_broken | 15 | 14 |

Only one site changed outcome between the two runs (site_broken to ok).

16 workers was about 26% faster, with no increase in rate limits or blocks on this sample. Scaled to all 26,592 restaurants, the crawl is estimated at about 11 hours at most, against about 15 at 8 workers.

One site took about 17 minutes in both runs, and 28 of the 730 sites took over 60 seconds. More workers cannot shorten a single site's crawl, so a per-site time limit would be the next way to cut the total.

## Step 5
time python src/cli.py extract --table data/processed/places_random_pilot/seed7_n1000/crawl_table.csv --run-id random_1000_v1
- turns the pages the crawl saved into results
- For each of the 730 crawl jobs, in the random_1000_v1 batch, it:
1. Opens the saved homepage and menu pages (HTML and PDF) and pulls out the readable text.
2. Hashes each page's text to spot duplicate pages. Duplicates are recorded and not counted again.
3. Runs the allergen detector over the unique text and counts matches in the signal groups (detector v1.5 at the time; this run was later re-extracted with v1.6, and the six groups are described in `detector.md`).
4. Stores those counts and the extraction status in the database. The status says whether extraction completed or why it didn't, for example when no homepage was retrieved.
   
Results: it took 2:21. 644 were extracted and 86 not evaluated.

## Step 6
python src/join_results.py --run-id random_1000_v1 --n 1000 --seed 7
- copies each group's result to every restaurant in the group
- output is results.csv.

## Step 7
python src/funnel.py --n 1000 --seed 7 --out data/processed/places_random_pilot/seed7_n1000/funnel.md

### Total Time
Total time: about 47 minutes

This run was later re-extracted and re-joined with detector v1.6 (no new crawling), and its `funnel.md` was regenerated.

## Run 2: 6,000 new restaurants (seed 8, run ID `final_6000_v1`)

Drawn from the same cleaned table as run 1, with `--exclude` pointing at run 1's `sample.csv`, so no restaurant appears in both (the overlap check returned 0). The draw left out 995 restaurants: the 1,000 from run 1, minus 5 that the venue rules now exclude anyway.

| Step | What it did | Result |
|---|---|---|
| Draw | `places_sample_pilot.py --n 6000 --seed 8 --exclude .../seed7_n1000/sample.csv` | 6,000 restaurants, 0 overlap with run 1 |
| Places test | `--lookup --limit 50` | healthy, nothing unexpected |
| Places lookup | `--lookup` (billed) | 4,674 own site, 1,167 none, 120 social or listing, 27 ordering or booking, 10 no result, 2 API errors |
| Group | `group_for_crawl.py --include-unreviewed` | 3,866 crawl jobs for 4,674 restaurants, 1,024 restaurants share a crawl |
| Crawl | `cli.py crawl --workers 16`, first a `--limit 100` slice, then all | 3,866 crawled, 0 failed (3,423 homepages retrieved) |
| Extract | `cli.py extract`, then again after installing `cryptography` | 3,411 of 3,423 crawls completed (see the funnel) |
| Join | `join_results.py --run-id final_6000_v1 --n 6000 --seed 8` | `results.csv`, detector 1.6 |
| Funnel | `funnel.py --n 6000 --seed 8 --out .../funnel.md` | `funnel.md` |

Notes:

- `--include-unreviewed` is used because the Places results were not checked by hand for this run. Without it, `group_for_crawl.py` would crawl only restaurants whose `review` cell says `correct`, which is zero here. The unreviewed share is a limitation (see `limitations.md`).
- Every one of the 3,866 crawl jobs ended with exactly one outcome file. 
- Cost: the Places lookups use the Text Search Enterprise SKU. 1,000 requests a month are free and the rest cost $35 per 1,000, which is about $210 for 6,000 lookups. The account was on a free trial credit, with a budget alert at $250.
- Several PDF menus were encrypted (AES) and failed until `cryptography` was installed. Extraction was run again after that. One PDF still warns about a stream with too many tokens (`extract_warnings.txt`).

## Merging the two runs

```bash
python src/merge_runs.py                      # merges seed7_n1000 and seed8_n6000 into merged/
python src/funnel.py --n 7000 --seed 0 --dir data/processed/places_random_pilot/merged --out data/processed/places_random_pilot/merged/funnel.md
python src/build_map.py --results data/processed/places_random_pilot/merged/results.csv --output data/processed/places_random_pilot/merged/map
cp data/processed/places_random_pilot/merged/map/index.html site/index.html
```

`merge_runs.py` adds a `sample_run` column, refuses to merge if a CAMIS appears twice or the columns differ, and prints a score summary per run and combined. The funnel for the merged folder reports 7,000 restaurants; see `results.md`.
