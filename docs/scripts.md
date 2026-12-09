# Scripts reference

What each script in `src/` reads and writes. Run any of them with `-h` for its exact options. Commands in order are in the README.

| Script | Reads | Writes | Notes |
|---|---|---|---|
| `cli.py clean` (uses `clean.py`) | the raw DOHMH CSV | `data/cleaned/restaurants_<date>.csv`, an excluded-venues file, and a `_report.json` | One row per restaurant. Does not delete anyone: `exclude_reason` marks the ones left out |
| `places_smoke.py` | `.env` | nothing | One Places request to check the key works |
| `places_pilot.py` | `data/test_restaurants.csv` | `data/processed/places_pilot/` | Checks Places matches against restaurants whose sites are known |
| `places_sample_pilot.py` | the cleaned table | `sample.csv`, and with `--lookup` `review.csv` and `cache/` | Draws a random sample of in-study restaurants (`--n`, `--seed`, `--exclude`), then optionally looks each one up in Google Places (billed). Responses are cached, so a rerun does not pay again. The file name is historical |
| `group_for_crawl.py` | `review.csv` | `crawl_table.csv`, `groups.csv` | One crawl job per brand and website, so a chain's site is crawled once. `--include-unreviewed` also crawls own sites with no hand review |
| `cli.py crawl` | `crawl_table.csv` | pages, outcome JSON files, database rows | See `crawler.md` |
| `cli.py extract` | saved pages | database rows, `extract_log.txt`, `extract_warnings.txt` | See `crawler.md` and `detector.md` |
| `cli.py summary` | database | terminal output | How many restaurants needed or used a browser |
| `join_results.py` | database, `groups.csv` | `results.csv` | Copies each crawl group's result to every restaurant in the group and adds the score. Uses only extractions for the current detector version |
| `funnel.py` | `review.csv`, `results.csv` | markdown (terminal, and `--out` file) | The funnel tables used in `results.md` |
| `breakdowns.py` | `results.csv`, `review.csv`, cleaned table | markdown (terminal, and `--out` file) | Results by borough, chain and cuisine. A chain is a brand with 5 or more restaurants in the whole study population |
| `merge_runs.py` | `review.csv` and `results.csv` of several run folders | a `merged/` folder | Stacks runs and adds a `sample_run` column. Stops if a restaurant appears twice or the columns differ |
| `build_map.py` | `results.csv`, cleaned table | `map/index.html` | One self-contained HTML page (Leaflet). Colours and tier names come from `tiers.py` |
| `scoring.py`, `tiers.py` | | | The score rules and the tier labels. See `scoring.md` |
| `chain_test_pilot.py` | a small list of chains | `data/processed/chain_test/` | Early test of how chain locations share one site |

Run folders are named `seed<S>_n<N>` inside `data/processed/places_random_pilot/`. Scripts that take `--n` and `--seed` use them to find the folder, or take `--dir`, `--groups` or `--results` to point somewhere else.
