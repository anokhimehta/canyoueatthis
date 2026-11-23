# Raw restaurant data: cleaning notes

Source: DOHMH NYC Restaurant Inspection Results, Nov 10 copy (295,292 rows, 31,488 distinct restaurants by CAMIS). One row is one violation from one inspection, so a restaurant appears many times.

## Open decisions (TODO)

- [ ] **Decide what counts as "too old" of an inspection.** Restaurants whose latest inspection is very old are probably closed. Crawling them wastes time, and including them would count closed restaurants in our results. Decide on a cutoff (for example last inspection within 1 year, 2 years, or something else) together with Lava.
  - To decide: for each CAMIS, take its most recent inspection date, then count how many restaurants each possible cutoff would keep.
  - `1900-01-01` is a placeholder for "not yet inspected," so it must not be treated as a real date when finding the most recent inspection.
  - Write the final cutoff and the reasoning here once decided.

- [ ] **Fix missing and zero coordinates when we get to the map.** The collapsed restaurant table still carries `0` latitude/longitude for some restaurants (about 813 had bad coordinates in the raw data), and a `0` would plot in the Atlantic Ocean. At the visualization step: turn `0` into missing, add a `has_valid_coords` column, and either leave those restaurants off the map or backfill their coordinates from the Google Places lookup. Coordinates do not affect the crawl or the borough, cuisine, and chain comparisons.

## How the cleaned table is made

Run `python src/cli.py clean`. It reads the newest file in `data/raw/` and writes, to `data/cleaned/` (not committed, rebuild it any time):

- `restaurants_<snapshot date>.csv`: one row per restaurant, keyed by `camis`.
- `restaurants_<snapshot date>_report.json`: restaurant-level counts for that run. Use this file for numbers, not this page, because the counts change when the raw file is refreshed.

What it does:

- Drops exact duplicate rows.
- Trims and collapses spaces in text; empty text becomes missing.
- Turns the `1900-01-01` "not inspected yet" date into missing, then takes each restaurant's latest real inspection date.
- Turns borough `0` and latitude/longitude of `0` into missing, and adds `has_valid_coords`.
- Adds `has_real_inspection_date`, plus `source_file` and `snapshot_date` on every row so we know which download a table came from.
- Keeps `camis`, `zipcode`, `phone` and `building` as text, so leading zeros survive.
- Stops with an error if a needed column is missing or more than 1% of dates cannot be read.

It does not drop any restaurant. The "too old" cutoff and what counts as a restaurant are still open (above) and will read this table.

## Findings so far

Counts are restaurants, not rows (the raw file has one row per violation, so row counts look much worse). Nov 10 file, from the report:

- 295,292 raw rows, 225 exact duplicates, 31,488 restaurants.
- 103 restaurants have borough `0` (probably recoverable from zipcode).
- 508 restaurants have no zipcode, 63 have no phone.
- 813 restaurants have no valid coordinates. For every one of them, all rows are bad, so coordinates cannot be borrowed from another row.
- 4,008 restaurants (12.7%) have only the `1900-01-01` placeholder, so `last_inspection` is missing. A filter like `last_inspection >= cutoff` would drop them silently, so the cutoff rule must say what to do with them.
- Name, cuisine, address, phone, zipcode and borough never differ between a restaurant's rows, so taking the first value is safe.
- Restaurants kept by cutoff (latest real inspection within N months of Nov 10): 12 months 21,257; 18 months 25,493; 24 months 26,592; 36 months 27,144.
