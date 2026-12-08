# canyoueatthis

How much allergen info do NYC restaurants actually put online? This is our Big Data final project (NYU, Fall 2026).

## Setup

We use Python 3.10 or newer. From the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Needed for browser-assisted crawling (menus built by JavaScript): download the browser once.

```bash
playwright install chromium
```

Check it worked:

```bash
python -c "import requests, bs4; print('ok')"
```

You need to run the `source` line again each time you open a new terminal. The `.venv/` folder is not committed, so everyone builds their own from `requirements.txt`. If you add a package, add it to `requirements.txt` too.

## Getting the raw data

The raw restaurant file is too big for GitHub (about 159 MB, and GitHub stops at 100 MB), so it is **not** in the repo. For now we can each keep our own copy, don't commit it.

**The dataset:** [DOHMH NYC Restaurant Inspection Results](https://data.cityofnewyork.us/Health/DOHMH-New-York-City-Restaurant-Inspection-Results/43nn-pn8j/about_data) from NYC Open Data.

**Use our Nov 10 copy, not a fresh download.** NYC Open Data updates every day and only gives you the newest version, so a new download won't match ours. Grab the file from our shared Drive folder instead: [Download from Drive](https://drive.google.com/file/d/1jy55Gz5XnkB20yfPmWjm_Tm6InAwjtSt/view?usp=sharing)

**Where to put it:**

```text
canyoueatthis/
└── data/
    └── raw/
        └── DOHMH_New_York_City_Restaurant_Inspection_Results_20261110.csv
```

Make the `data/raw` folders if they aren't there yet, and keep the filename exactly the same.

**Quick check that it worked:**

```python
df = pd.read_csv(RAW_PATH, dtype={"CAMIS": str, "ZIPCODE": str, "PHONE": str}, low_memory=False)
print(df.shape)  # should be (295292, 27)
```

If the numbers are different, you've got a different version of the file.

## Why we use Google Places

The inspection data tells us which restaurants exist and where they are, but not what their websites are. The crawler needs a website for every restaurant, so we use the Google Places API to look each one up by name and address.

```text
Inspection data (name, address)  ->  Google Places (website)  ->  crawl  ->  extract
```

Places also helps us identify restaurants for which no official website was found, or only a social or delivery page was returned. That share is a result in itself, since it affects our ability to evaluate online allergen disclosure.

Before using Places on the full list we check how often it returns the right website for restaurants whose sites we already know:

```bash
python src/places_smoke.py     # one request, checks the key works
python src/places_pilot.py     # checks matches against data/test_restaurants.csv
```

Put your key in `.env` as `GOOGLE_PLACES_KEY=...` (never commit it). Each lookup costs money and is billed to the account, so the pilot caches responses in `data/processed/places_pilot/`. Get your own key from the Google Cloud console and restrict it to Places API (New).
## Cleaning the raw data

```bash
python src/cli.py clean
```

Turns the raw inspection file (one row per violation) into one row per restaurant in `data/cleaned/` (not committed, rebuild any time). No restaurant is deleted: the `exclude_reason` column marks the ones left out of the study, either `not_yet_inspected` or `inspection_too_old` (cutoff is `INSPECTION_CUTOFF_MONTHS` in `src/config.py`, currently 24), or a kind of place that is not an ordinary restaurant, matched on its name: `school`, `cafeteria`, `caterer`, `cinema` or `stadium_arena` (rules are `VENUE_RULES` in `src/config.py`). The restaurants left out by name are listed in `excluded_venues_<date>.csv` so they can be checked. Details and counts: `docs/raw_restaurant_data.md`.

## Testing Google Places on a random sample

`src/places_sample_pilot.py` checks whether Google Places finds the right website for restaurants picked at random from the cleaned table (only those in the study). Nothing is crawled.

```bash
python src/places_sample_pilot.py                       # draw 100 restaurants, no API calls
python src/places_sample_pilot.py --lookup --limit 3    # look up 3 first (billed)
python src/places_sample_pilot.py --lookup              # look up all of them (billed)
python src/places_sample_pilot.py --score               # after you fill in the review column
```

Each lookup searches Places for the restaurant's name and address and keeps the top result's name, address and website. The `website_type` column says whether that website is the restaurant's own site, a social or listing page, an ordering or booking site, or missing. Open `review.csv`, check each website, and type `correct`, `wrong` or `unsure` in the `review` column. Responses are cached, so rerunning does not bill twice, and `--lookup` refuses to run once `review.csv` has your answers in it. Results are in `data/processed/places_random_pilot/seed<S>_n<N>/` (not committed). The seed (`--seed`, default 42) makes the same sample every time.

### Running the crawl on the random sample

After reviewing, build the crawl table and run the normal pipeline on it:

```bash
python src/group_for_crawl.py
python src/cli.py crawl --table data/processed/places_random_pilot/seed42_n100/crawl_table.csv --run-id random_100_v1 --workers 8
python src/cli.py extract --table data/processed/places_random_pilot/seed42_n100/crawl_table.csv --run-id random_100_v1 --workers 8
```

`group_for_crawl.py` keeps the restaurants whose link was marked `correct`, groups locations of the same brand on the same main website, and writes one row per group to `crawl_table.csv` (plus `groups.csv`, which lists every restaurant and its group). `summary` only reports browser usage for now. The funnel and a spot check of the results are in `docs/places_random_pilot.md`. In the first run (`random_100_v1`), 12 of 55 retrieved sites had explicit allergen language, but a spot check showed the detector misses some, so treat that as a lower bound.

## Running the pipeline

The pipeline has two main steps: crawling restaurant websites and extracting allergen-related information from the pages that were saved.

We are also working on Google Places API integration to match restaurants from NYC Open Data to their websites. The output of that step will be used as input for the crawling pipeline.

### Run ID configuration

Each pipeline run is organized using a `RUN_ID`, configured in `src/config.py`.

```python
RUN_ID = "pilot_2026-11-24"
```

You can also specify a run ID directly from the command line without changing the config file:

```bash
python src/cli.py crawl --table path/to/restaurants.csv --run-id pilot_100_v1
```

The `RUN_ID` determines where the pipeline saves its files:

```text
data/
├── raw/<RUN_ID>/<crawl_id>/<camis>/
├── outcomes/<RUN_ID>/<crawl_id>/
├── processed/<RUN_ID>/<crawl_id>/<extraction_id>/
└── database/
    └── restaurants.db
```

- **New data collection:** Use a new `RUN_ID` to keep the results separate from previous runs.
- **Rerunning the same collection:** Keep the existing `RUN_ID`. Completed crawls will be skipped unless you use `--force`.
- **Re-extracting results:** Keep the same `RUN_ID` to extract information from previously saved pages without crawling the websites again.

Each crawl and extraction attempt gets its own ID, so previous results are preserved.

Make sure to use the same run ID for crawling, extraction, and summaries.

### Crawl restaurant websites

To crawl one restaurant, provide its restaurant ID, name, and website:

```bash
python src/cli.py crawl --camis 12345678 --name "Restaurant Name" --url https://example.com
```

Replace the example values with the restaurant's actual information.

To crawl restaurants from a CSV, use:

```bash
python src/cli.py crawl --table path/to/restaurants.csv
```

The CSV needs these columns:

- `camis`
- `name`
- `url`

Optional columns include `borough`, `cuisine`, and `zip_code`.

You can limit the number of restaurants crawled:

```bash
python src/cli.py crawl --table path/to/restaurants.csv --limit 20
```

By default, the crawler skips restaurants that already have completed crawls for the same run ID. Use `--force` to crawl them again.

### Concurrent crawling

By default, restaurants are crawled one at a time. You can use `--workers` to crawl multiple restaurants at once:

```bash
python src/cli.py crawl --table path/to/restaurants.csv --run-id pilot_100_v1 --workers 8
```

We tested different worker counts on the same 10 restaurants:

| Workers | Runtime | Speedup |
|---|---|---|
| 1 | 115.57 seconds | 1x |
| 4 | 35.09 seconds | 3.29x |
| 8 | 26.34 seconds | 4.39x |

Using 8 workers reduced crawling time by about 77% while retrieving the same number of pages in our benchmark.

Restaurants sharing the same domain are crawled one at a time within the batch to avoid sending simultaneous requests to the same domain. If one restaurant fails, the rest of the batch can continue.

If you interrupt a crawl, you can run the same command again with the same run ID to resume it.

### Browser-assisted crawling

Some websites use JavaScript to load their menus. The crawler can use Playwright to retrieve additional content when needed.

There are three rendering options:

- `--render auto`: Use the browser when needed (default).
- `--render always`: Use browser rendering.
- `--render never`: Only use regular HTTP requests.

For example:

```bash
python src/cli.py crawl --table path/to/restaurants.csv --render auto --workers 8
```

### Extract allergen-related information

After crawling, extract information for one or more restaurants using their IDs:

```bash
python src/cli.py extract --camis 12345678
```

Multiple restaurant IDs can be provided:

```bash
python src/cli.py extract --camis 12345678 23456789
```

Or extract results for restaurants listed in a CSV:

```bash
python src/cli.py extract --table path/to/restaurants.csv
```

If you specified a custom run ID when crawling, use it again when extracting:

```bash
python src/cli.py extract --table path/to/restaurants.csv --run-id pilot_100_v1
```

The extractor processes saved HTML and PDF files and looks for:

- Explicit allergen disclosures
- Named allergens, such as peanuts, milk, eggs, and wheat
- Instructions to notify or ask staff about allergies
- Dietary labels, such as GF, DF, and vegan
- Cross-contact or cross-contamination warnings

Results include restaurant-wide counts and page-level details, including the source URL, discovery method, text length, and detected signals.

Exact duplicate pages are identified and excluded from restaurant-wide signal counts.

**Important:** A named allergen appearing on a menu does not necessarily mean the restaurant explicitly discloses allergen information. These signal categories are tracked separately.

Extraction results also have a status:

- `completed`: Readable website content was extracted and evaluated.
- `not_evaluated`: No readable content was available to evaluate.
- `error`: An unexpected error occurred during extraction.

A restaurant with no detected signals is different from a restaurant that could not be evaluated. Also, a completed extraction does not necessarily mean we successfully retrieved the actual food menu.

### Run summary

To see a summary of browser-assisted crawling for a particular run:

```bash
python src/cli.py summary --run-id pilot_100_v1
```

This shows how many crawl attempts needed a browser, how many used one, and how many recovered additional text.

## Database and storage

We use SQLite to store structured pipeline results. The database is created automatically when running the pipeline, so there is no separate database setup needed.

The database is stored at:

```text
data/database/restaurants.db
```

The database contains five main tables:

- `restaurants`: Restaurant IDs, names, website URLs, and available metadata.
- `crawl_runs`: Crawl attempts, run IDs, and crawl outcomes.
- `pages`: Retrieved pages, source URLs, file paths, and retrieval statuses.
- `extraction_runs`: Extraction attempts, detector versions, and extraction results.
- `signals`: Detected allergen-related patterns and match counts.

Raw HTML and PDF files are still saved locally rather than inside the database. Crawl outcomes and processed extraction results are also saved as JSON files so we can inspect them without querying the database.

For now, we each have our own local database. We can consolidate our results when we finish collecting the full dataset.

## Allergen detector versioning

The detector version is defined in `src/config.py`:

```python
DETECTOR_VERSION = "1.3"
```

Each extraction result records which detector version was used. This helps us keep track of changes to our detection patterns and compare results across different versions.

### Version history

| Version | Changes |
|---|---|
| 1.0 | Initial implementation of the five allergen signal categories. |
| 1.1 | Refined explicit allergen disclosure patterns and reduced false positives from dietary labels. |
| 1.2 | Added detection of warnings about restaurants being unable to provide or guarantee an allergen-free environment. |
| 1.3 | Expanded allergy instruction detection and dietary labels, including lowercase and mixed-case abbreviations, combined tags, footnote markers, modification options, and additional dietary terms. Improved word boundaries to reduce false positives. |

### Updating the detector

Whenever we make changes that affect how allergen signals are detected or counted:

1. Update the relevant detection patterns or extraction logic.
2. Add or update regression tests.
3. Run the automated test suite.
4. Increment `DETECTOR_VERSION` in `src/config.py`.
5. Re-run extraction on previously saved benchmark data and compare the results.
6. Update the version history and record the date and results of the validation.

Changes to documentation, crawling performance, or database storage that do not affect signal detection do not require a detector version update.

We do not need to crawl websites again just because the detector changes. We can re-extract information from the saved HTML and PDF files.

## Publishing the map

Live map: https://anokhimehta.github.io/canyoueatthis/

The map is a single self-contained HTML file. Only `site/index.html` is published, through GitHub Pages, by `.github/workflows/pages.yml` whenever it changes on `main`.

To refresh it, build the map, copy it over, and commit:

```bash
python src/build_map.py --n 1000 --seed 7
cp data/processed/places_random_pilot/seed7_n1000/map/index.html site/index.html
```

In the repository settings, set Pages, Source to "GitHub Actions" once. The map is then served at `https://<owner>.github.io/<repo>/`.

## Running tests

Run the automated tests from the project folder:

```bash
python -m pytest -q
```

You can also run the tests using unittest:

```bash
python -m unittest discover -s tests -v
```

The tests cover crawling, menu discovery, HTML and PDF extraction, allergen signal detection, duplicate content handling, SQLite persistence, concurrent crawling, and CLI functionality.

### Testing and validation history

| Date | Changes tested | Results |
|---|---|---|
| By 2026-11-27 | SQLite integration | 125 tests passed |
| By 2026-11-27 | Concurrent crawling and CLI integration | 132 tests passed |
| By 2026-11-27 | Detector v1.1 | 136 tests passed |
| 2026-11-27 | Detector v1.2 | Validated against the 10-restaurant benchmark |
| 2026-11-27 | 100-restaurant pilot | 85 completed extractions, 15 not evaluated, 0 unexpected processing failures |
| 2026-12-03 | Detector v1.3 | 179 tests and 67 subtests passed. Re-extracted the 100-restaurant pilot and performed targeted manual spot-checks. |

When making significant changes to the pipeline, update this table with the date, what was tested, and the results.

Passing automated tests does not necessarily mean that all allergen information is being detected correctly. We also need to manually validate our results against actual restaurant websites and menus.

## Pilot results

### 100-restaurant pilot (November 27, 2026)

We created a manually selected sample of 100 NYC restaurants to test the pipeline on a larger variety of websites and menu formats.

The input CSV is located at:

```text
data/pilot_restaurants_100_ready.csv
```

The pilot used:

- Run ID: `pilot_100_v1`
- Detector version: `1.2` initially, re-extracted with `1.3` on December 3, 2026
- Workers: `8`
- Restaurants: `100`

To run the pilot using the current detector version:

```bash
python src/cli.py crawl --table data/pilot_restaurants_100_ready.csv --run-id pilot_100_v1 --workers 8

python src/cli.py extract --table data/pilot_restaurants_100_ready.csv --run-id pilot_100_v1

python src/cli.py summary --run-id pilot_100_v1
```

### Crawl and extraction results

| Metric | Count |
|---|---|
| Total restaurants | 100 |
| Successfully retrieved websites | 87 |
| Completed extractions | 85 |
| Not evaluated | 15 |
| Menu candidates retrieved | 65 |
| Homepage inaccessible | 13 |
| No menu links found | 12 |
| External platform found | 10 |
| Duplicate pages identified | 12 |
| Unexpected processing failures | 0 |

The final crawling invocation took about 2 minutes and 30 seconds (76 newly crawled restaurants and 24 previously completed restaurants skipped). Extraction across all 100 restaurants took about 47 seconds.

### Preliminary allergen signals

Of the 85 restaurants with completed extractions:

| Signal category | v1.2 restaurants | v1.3 restaurants | v1.3 percentage |
|---|---|---|---|
| Explicit allergen disclosures | 9 | 9 | 10.6% |
| Named allergens | 55 | 55 | 64.7% |
| Dietary labels | 42 | 47 | 55.3% |
| Instructions to notify staff | 7 | 12 | 14.1% |
| Cross-contact warnings | 10 | 10 | 11.8% |

Detector v1.3 was evaluated using the same saved HTML and PDF files as v1.2, without additional crawling. Both versions successfully evaluated 85 restaurants, with 15 not evaluated and no unexpected processing failures.

The updated detector identified dietary labels and allergy instructions in five additional restaurants each, while the other signal categories remained unchanged. Targeted manual spot-checks of saved website text confirmed newly detected dietary tags at Win Son Bakery and allergy instructions at `pilot_032`.

These are preliminary automated results and have not been comprehensively manually validated yet. Match counts may include repeated information within or across pages. Increased detection coverage does not necessarily establish improved detector accuracy.

The pilot suggests that restaurants may provide ingredient information more often than explicit allergen disclosures. However, we still need to account for incomplete menu retrieval, incorrect website matches, and detector limitations.

The pilot is a manually selected sample and is not representative of all NYC restaurants. It also uses temporary restaurant IDs rather than actual CAMIS identifiers.

## Please never commit

- the raw data and downloaded website files (`data/raw/`) or the cleaned table (`data/cleaned/`)
- generated crawl outcomes (`data/outcomes/`)
- generated extraction results (`data/processed/`)
- local SQLite databases (`data/database/`)
- API keys (`.env`)
- your virtual environment (`.venv/`)

Make sure these are covered by `.gitignore` before committing changes.

Input CSVs used for testing, such as the 100-restaurant pilot CSV, can be committed as long as they do not contain sensitive information.

Also, don't edit the raw CSV. All our cleaning happens in code and gets saved to new files.