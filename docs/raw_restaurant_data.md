# Raw restaurant data: cleaning notes

Source: DOHMH NYC Restaurant Inspection Results, Nov 10 copy (295,292 rows, 31,488 distinct restaurants by CAMIS). One row is one violation from one inspection, so a restaurant appears many times.

## Decisions and open checks

**Inspection cutoff: 24 months (in use).** Set in `src/config.py` as `INSPECTION_CUTOFF_MONTHS` (change it there, or use `clean --cutoff-months N`, and re-run). Restaurants past it get `exclude_reason = inspection_too_old`; they are kept in the table, not deleted.

- Why 24: among restaurants with a real date, routine inspections are about a year apart (median 11.7 months, 90% within 19, 95% within 21, 99% within 26). 24 months keeps nearly every open restaurant that is just overdue, while 12 or 18 months would drop many of them.
- The 4,008 restaurants with only the `1900-01-01` placeholder get `exclude_reason = not_yet_inspected`. Each has a single raw row with no inspection type, violations, score or cuisine. Treating them as new places is a reading of the data, not something the file says.
- Checks not done yet: look up about 50 restaurants whose last inspection is 18 to 36 months old in Google Places (`business_status`) to see whether the cutoff drops places that are still open, and spot-check about 20 of the `not_yet_inspected` ones. Also run the main results at 18 and 24 months to see whether they change.

**Coordinates.** About 813 restaurants had missing or zero coordinates in the raw data. The cleaning step turns `0` into missing and adds `has_valid_coords`. The map leaves those restaurants off and counts them on the page (107 of the 7,000 sampled restaurants). Coordinates do not affect the crawl, the score, or the borough and cuisine comparisons.

## How the cleaned table is made

Run `python src/cli.py clean`. It reads the newest file in `data/raw/` and writes, to `data/cleaned/` (not committed, rebuild it any time):

- `restaurants_<snapshot date>.csv`: one row per restaurant, keyed by `camis`.
- `restaurants_<snapshot date>_report.json`: restaurant-level counts for that run. Use this file for numbers, not this page, because the counts change when the raw file is refreshed.
- `excluded_venues_<snapshot date>.csv`: every restaurant left out because of its name (see below), so the rules can be checked by eye.

What it does:

- Drops exact duplicate rows.
- Trims and collapses spaces in text; empty text becomes missing.
- Turns the `1900-01-01` "not inspected yet" date into missing, then takes each restaurant's latest real inspection date.
- Turns borough `0` and latitude/longitude of `0` into missing, and adds `has_valid_coords`.
- Adds `has_real_inspection_date`, plus `source_file` and `snapshot_date` on every row so we know which download a table came from.
- Adds `brand_key`: the name in lowercase with apostrophes, store numbers (`#3685`) and endings like Inc or Corp removed, so `DUNKIN'`, `DUNKIN #1234` and `Dunkin` all become `dunkin`. It is a label only and no restaurant is removed. Names that differ in actual words (`dunkin` vs `dunkin donuts`) stay different. Same-name restaurants are only treated as one brand later, when they also share a website (the same main domain).
- Adds `exclude_reason`: blank means the restaurant is in the study. Otherwise it says why not: `not_yet_inspected` or `inspection_too_old` (the cutoff counts back from the date of the raw file, not from today), or one of the venue reasons below. A restaurant that fails an inspection check keeps that reason, and the venue reasons only apply to the rest. To get the study population, keep the rows where `exclude_reason` is blank.
- Keeps `camis`, `zipcode`, `phone` and `building` as text, so leading zeros survive.
- Stops with an error if a needed column is missing or more than 1% of dates cannot be read.

It does not drop any restaurant, so the full list stays available.

### What counts as a restaurant

The file has places that are not ordinary restaurants, and nothing in it marks them (the cuisine field has no such category, and most are listed as `American`). So they are matched on the name, with whole-word rules in `VENUE_RULES` in `src/config.py`. A match sets `exclude_reason`:

| `exclude_reason` | What it catches | Kept on purpose |
|---|---|---|
| `school` | school, college, university, P.S. followed by a number, preschool, daycare | `College Point` names, `The University Club` |
| `cafeteria` | employee, staff and executive dining or cafeteria, dining halls, commissaries | a bare `cafeteria` ("Tico's Cafeteria", "Moody's Cafeteria"), because many are real diners |
| `caterer` | names with catering or caterers | names that also say restaurant, cafe, deli, bakery, pizza, grill, bar, sweets and similar |
| `cinema` | cinema, AMC, Regal, Cinepolis, IMAX | stage theaters (`Theatre`), which are left in for now |
| `stadium_arena` | stadium, arena, ballpark, Citi Field, MetLife, Barclays | `Stadium Deli`, hotels near Madison Square Garden |

This is keyword matching, so it will have some misses and a few wrong calls. Open the `excluded_venues_<date>.csv` file after each run and scan it. Change a rule in `config.py` and re-run `clean` to fix one. Counts are in the report (`excluded_school`, `excluded_cafeteria`, and so on).

Colleges count as schools, and only catering-only names count as caterers. These are the current rules, not settled definitions. If the study population changes, a random sample drawn earlier no longer matches a fresh draw (5 restaurants in the first 1,000-restaurant sample would now be excluded by the venue rules).

## Findings so far

Counts are restaurants, not rows (the raw file has one row per violation, so row counts look much worse). Nov 10 file, from the report:

- 295,292 raw rows, 225 exact duplicates, 31,488 restaurants.
- 103 restaurants have borough `0` (probably recoverable from zipcode).
- 508 restaurants have no zipcode, 63 have no phone.
- 813 restaurants have no valid coordinates. For every one of them, all rows are bad, so coordinates cannot be borrowed from another row.
- 4,008 restaurants (12.7%) have only the `1900-01-01` placeholder, so `last_inspection` is missing. A filter like `last_inspection >= cutoff` would drop them silently, so the cutoff rule must say what to do with them.
- Name, cuisine, address, phone, zipcode and borough never differ between a restaurant's rows, so taking the first value is safe.
- Restaurants kept by cutoff (latest real inspection within N months of Nov 10): 12 months 21,257; 18 months 25,493; 24 months 26,592; 36 months 27,144.
- With the 24 month cutoff: 26,592 restaurants pass the inspection checks, 4,008 are `not_yet_inspected` and 888 are `inspection_too_old`. The venue rules then leave out 250 more (38 cafeteria, 69 caterer, 40 cinema, 38 school, 65 stadium or arena), so 26,342 restaurants are in the study (`restaurants_in_study` in the report).
