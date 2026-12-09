# Documentation index

The main README in the project root is the user guide for running the pipeline. This folder holds everything else: how things work, what was run, and what came out.

| File | What it covers |
|---|---|
| `results.md` | Final-run results: the funnel, score distribution, signals, and breakdowns by borough, chain and cuisine |
| `limitations.md` | Known issues and what the numbers do and do not mean. Read before quoting results |
| `validation.md` | Test history, the 100-restaurant manual test, consistency checks, and the manual review sheet |
| `run_log.md` | What was run, in order, with timings: the 1,000-restaurant run, the 6,000-restaurant run, and the merge |
| `scoring.md` | The Allergen Information Score: tiers and how to read them |
| `detector.md` | The six signal groups, how text is read, the version history, and how to change the detector |
| `crawler.md` | How the crawler and extractor work, crawl outcomes and menu discovery statuses |
| `scripts.md` | What each script in `src/` reads and writes |
| `data.md` | Data layers, folder layout, the SQLite tables, and run IDs |
| `raw_restaurant_data.md` | Notes on the inspection data, the cleaning rules, and the study population |
| `places_lookup_notes.md` | Notes from the first 100-restaurant Google Places baseline |
| `crawler_test_observations.md` | Observations from tests on single restaurant websites |
