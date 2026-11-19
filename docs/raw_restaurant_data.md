# Raw restaurant data: cleaning notes

Source: DOHMH NYC Restaurant Inspection Results, Nov 10 copy (295,292 rows, 31,488 distinct restaurants by CAMIS). One row is one violation from one inspection, so a restaurant appears many times.

## Open decisions (TODO)

- [ ] **Decide what counts as "too old" of an inspection.** Restaurants whose latest inspection is very old are probably closed. Crawling them wastes time, and including them would count closed restaurants in our results. Decide on a cutoff (for example last inspection within 1 year, 2 years, or something else) together with Lava.
  - To decide: for each CAMIS, take its most recent inspection date, then count how many restaurants each possible cutoff would keep.
  - `1900-01-01` is a placeholder for "not yet inspected," so it must not be treated as a real date when finding the most recent inspection.
  - Write the final cutoff and the reasoning here once decided.

- [ ] **Fix missing and zero coordinates when we get to the map.** The collapsed restaurant table still carries `0` latitude/longitude for some restaurants (about 813 had bad coordinates in the raw data), and a `0` would plot in the Atlantic Ocean. At the visualization step: turn `0` into missing, add a `has_valid_coords` column, and either leave those restaurants off the map or backfill their coordinates from the Google Places lookup. Coordinates do not affect the crawl or the borough, cuisine, and chain comparisons.

## Findings so far

- 225 fully duplicate rows (safe to drop).
- 298 rows have borough `0`.
- 3,124 rows have a missing zipcode. All zipcodes that exist are 5 characters.
- 4,699 rows have missing (1,639) or zero (3,060) latitude/longitude. They belong to 813 restaurants, and in each of them every row is bad, so coordinates cannot be borrowed from another row. All 298 borough `0` rows are among these.
