# Data storage

How data moves through the pipeline and where each layer lives. For the commands that produce each layer, see the main README. For what each script reads and writes, see `scripts.md`.

## Layers

| # | Layer | What it is | Where |
|---|---|---|---|
| 1 | Source data | NYC DOHMH Restaurant Inspection Results, Nov 10 2026 copy. Never modified. | `data/raw/DOHMH_..._20261110.csv` (not committed) |
| 2 | Cleaned restaurants | One row per restaurant, keyed by CAMIS, with `exclude_reason` and `brand_key` | `data/cleaned/restaurants_<date>.csv` (not committed) |
| 3 | Sample and website lookup | The random sample, and what Google Places returned for each restaurant | `data/processed/places_random_pilot/seed<S>_n<N>/` (`sample.csv`, `review.csv`, `cache/`) |
| 4 | Crawl table and groups | One crawl job per brand and website, and which restaurants share each job | same folder (`crawl_table.csv`, `groups.csv`) |
| 5 | Raw page files | The saved HTML and PDF pages | `data/raw/<RUN_ID>/<crawl_id>/<camis>/page_N.html` or `.pdf` (not committed) |
| 6 | Crawl outcomes | One JSON file per crawl: outcome, pages, platforms found | `data/outcomes/<RUN_ID>/<crawl_id>/<camis>.json` (not committed) |
| 7 | Extraction results | Text lengths, signal counts and status per restaurant | SQLite database and `data/processed/<RUN_ID>/` |
| 8 | Joined results | One row per sampled restaurant with its signals and score | `data/processed/places_random_pilot/seed<S>_n<N>/results.csv` |
| 9 | Merged results | The sample runs stacked together | `data/processed/places_random_pilot/merged/` |

The folder name `places_random_pilot` is a legacy name. It holds the main sample runs, not only pilots.

Rules we follow:

- Everything is keyed by CAMIS, the one ID that links every table to every restaurant.
- Nothing is overwritten, only added. A new crawl or extraction gets its own ID, and the latest one for the current detector version is used.
- Failures are stored as data, not as missing rows. A restaurant with no website, a blocked site or an unreadable menu has a row that says so.
- Generated data is not committed (see the README for the list). The final-run `sample.csv`, `results.csv` and `funnel.md` files are the exception.

## SQLite database

All structured pipeline results go in one SQLite file, `data/database/restaurants.db`, created automatically on the first crawl. Raw pages stay as files on disk because they are large and are never edited.

| Table | One row per | Main columns |
|---|---|---|
| `restaurants` | restaurant | `camis` (primary key), `name`, `website_url`, `borough`, `cuisine`, `zip_code` |
| `crawl_runs` | crawl attempt | `crawl_id`, `camis`, `run_id`, `website_url`, `started_at`, `completed_at`, `outcome`, `menu_discovery_status`, `metadata_json` |
| `pages` | fetched page | `page_id`, `crawl_id`, `url`, `status`, `file_path`, `discovery_method`, `depth` |
| `extraction_runs` | extraction attempt | `extraction_id`, `crawl_id`, `detector_version`, `created_at`, `status`, `result_json` |
| `signals` | page, signal group and pattern | `extraction_id`, `page_id`, `signal_group`, `pattern`, `match_count` |

Why SQLite:

- Resumable crawling: each result is saved as soon as it is done, so a stopped run picks up where it left off when started again with the same run ID.
- A real primary key: `camis` keeps one row per restaurant.
- Easy to query and export, and it fits on one machine.

Limit for more than one person: SQLite is not meant for two computers writing to the same file. If people crawl different slices, each writes to their own database file and the results are merged by CAMIS afterwards. The joined `results.csv` files are plain CSV, so combining runs does not need the database (see `merge_runs.py` in `scripts.md`).

## Run IDs

Each crawl and extraction batch has a `RUN_ID` (for example `final_6000_v1`). It decides where files are saved and which results the join step reads. Use a new run ID for new data collection and the same run ID to resume or to re-extract. See the README for the full rules.
