# Data storage
We have lots of different layers of data:
1. Source Data - The NYC Open Restaurant Data. This is our baseline for what restaurants we will use and this should never be modified. This is updated on the NYC Open website daily, so we should have a fetching/update mechanism
2. Cleaned Restaurants - This should be one row per restaurant, keyed by CAMIS
3. Website Lookup - What Google Places returned for each restaurant. This could be CAMIS, place ID, website URL, lookup date, etc.
4. Crawled Pages - One row per page that we fetch. CAMIS, URL, page type, status, fetch time, path to saved file, etc
5. Raw Page Files - The HTML and PDFs themselves
6. Extracted Text - Plain text from each page

Key Notes:
- everything should be keyed by CAMIS. It is the one ID that links every table to every restaurant
- we shouldn't be overwriting anything, only adding

## Storing pipeline data in SQLite (draft plan, not built yet)

We will keep the data that moves through the pipeline in a single SQLite database file. The data fits on one machine, so we do not need a distributed system, and SQLite is one of the tools covered in class.

**What goes where**
- **Raw pages** (saved HTML and PDFs) stay as files on disk, in `data/raw/<camis>/`. They are large and are never edited.
- **Everything else** goes in the SQLite file, in small tables that are all keyed by `CAMIS` (the restaurant ID).

**Planned tables** (names and columns can change)
- `restaurants`: one row per restaurant, from the cleaned NYC Open Data table. It also serves as the crawl queue, with a status column such as pending, done, or a failure type (no website, blocked, image-only menu, and so on).
- `pages`: one row per page we fetched, with the URL, when we fetched it, and the path to the saved file.
- `signals`: the allergen signals found for each restaurant, and later the score, along with the detector version and date.

**Why SQLite**
- **Resumable crawling.** Each result is saved as soon as it is done, so if the crawl stops halfway we restart and it picks up the restaurants still marked pending.
- **A real primary key.** Making `CAMIS` the primary key lets the database enforce one row per restaurant.
- **Easy to query and export.** We can export tables to Parquet later and analyze them with DuckDB if we want.

**Rules we are following**
- Never overwrite old results. Add new rows with a date instead.
- Store failures as data, not as missing rows.
- The database file is not committed to git. It lives in `data/database/`, which is already ignored.

**Limitation for two people.** SQLite is not meant for two computers writing to the same file. If we crawl different slices, each of us writes to our own database file, and we merge them by `CAMIS` afterward.

**Not decided yet:** the exact columns, whether we use Spark on the text step, and anything about hosting or a public website.
