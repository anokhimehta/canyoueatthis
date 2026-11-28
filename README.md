# canyoueatthis

How much allergen info do NYC restaurants actually put online? This is our Big Data final project (NYU, Fall 2026).

## Setup

We use Python 3.10 or newer. From the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Only needed for `--render` (menus built by JavaScript): download the browser once.

```bash
playwright install chromium
```

Check it worked:

```bash
python -c "import requests, bs4; print('ok')"
```

You need to run the `source` line again each time you open a new terminal. The `.venv/` folder is not committed, so everyone builds their own from `requirements.txt`. If you add a package, add it to `requirements.txt` too.

## Getting the raw data

The raw restaurant file is too big for GitHub (about 159 MB, and GitHub stops at 100 MB), so it is **not** in the repo. For now we can each keep our own copy, don't commit it. Once we figure out database stuff we can obviously make this more seamless.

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

Places also tells us when a restaurant has no website, or only a social or delivery page. That share is a result in itself, since those restaurants cannot disclose allergens on a site.

Before using Places on the full list we check how often it returns the right website for restaurants whose sites we already know:

```bash
python src/places_smoke.py     # one request, checks the key works
python src/places_pilot.py     # checks matches against data/test_restaurants.csv
```

Put your key in `.env` as `GOOGLE_PLACES_KEY=...` (never commit it). Each lookup costs money and is billed to the account, so the pilot caches responses in `data/processed/places_pilot/`. Get your own key from the Google Cloud console and restrict it to Places API (New).

## Running the pipeline

The pipeline has two main steps: crawling restaurant websites and extracting allergen-related information from the pages that were saved.

**### Run ID configuration**

Each pipeline run is organized using a `RUN_ID`, configured in `src/config.py`.

Before starting a new data collection run, update the `RUN_ID` in that file:

```python
RUN_ID = "pilot_2026-11-24"
```

The `RUN_ID` determines where the pipeline saves its files:

```text
data/
├── raw/<RUN_ID>/
├── outcomes/<RUN_ID>/
└── processed/<RUN_ID>/
```

- **New data collection:** Change the `RUN_ID` to create separate folders for the new run.
- **Rerunning the same collection:** Keep the existing `RUN_ID`. The pipeline will reuse the same folders, and files for restaurants being crawled or extracted again may be overwritten.

Keeping the same `RUN_ID` is useful when testing changes or rerunning a collection. Use a new `RUN_ID` when you want to keep a separate copy of a previous collection.

**### Crawl restaurant websites**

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

You can limit the number of restaurants crawled:

```bash
python src/cli.py crawl --table path/to/restaurants.csv --limit 20
```

By default, the crawler skips restaurants that already have saved crawl results. Use `--force` to crawl them again.

**### Extract allergen-related information**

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

The extractor processes saved HTML and PDF files and looks for:

- Explicit allergen disclosures
- Named allergens, such as peanuts, milk, eggs, and wheat
- Instructions to notify or ask staff about allergies
- Dietary labels, such as GF, DF, and vegan
- Cross-contact or cross-contamination warnings

Results include restaurant-wide counts and page-level details, including the source URL, discovery method, text length, and detected signals.

**Important:** A named allergen appearing on a menu does not necessarily mean the restaurant explicitly discloses allergen information. These signal categories are tracked separately.

## Running tests

Run the automated tests from the project folder:

```bash
python -m pytest -q
```

The tests cover crawling, menu discovery, HTML and PDF extraction, allergen signal detection, and duplicate content handling.

## Please never commit

- the raw data (`data/raw/`)
- API keys (`.env`)
- your virtual environment (`.venv/`)

These are already in `.gitignore`, so you're covered as long as you don't force-add them.

Also, don't edit the raw CSV. All our cleaning happens in code and gets saved to new files.