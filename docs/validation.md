# Validation and test history

Passing automated tests does not mean allergen information is detected correctly. Automated tests check that the code behaves as written; the manual checks below compare results with real websites.

## Automated tests

```bash
python -m pytest -q
```

The tests cover crawling, menu discovery, HTML and PDF extraction, allergen signal detection, duplicate content handling, SQLite persistence, concurrent crawling, the CLI, Places sampling, grouping, joining, scoring, funnel, merging and the map build. They use small saved pages in `tests/fixtures`, so no internet is needed.

## History

When making a significant change to the pipeline, add a row with the date, what was tested and the result.

| Date | Changes tested | Results |
|---|---|---|
| By 2026-11-27 | SQLite integration | 125 tests passed |
| By 2026-11-27 | Concurrent crawling and CLI integration | 132 tests passed |
| By 2026-11-27 | Detector v1.1 | 136 tests passed |
| 2026-11-27 | Detector v1.2 | Validated against the 10-restaurant benchmark |
| 2026-11-27 | 100-restaurant manual test | 85 completed extractions, 15 not evaluated, 0 unexpected processing failures |
| 2026-12-03 | Detector v1.3 | 179 tests and 67 subtests passed. Re-extracted the 100-restaurant test and checked a few results by hand |
| Final run | `--exclude` option for sampling, `merge_runs.py` | New tests for the sampling and merging changes (`test_places_sample_pilot.py`, `test_merge_runs.py`) passed |

## Single-site tests

Early tests on single restaurants (a menu on the homepage, a menu on another page, a PDF menu, a JavaScript menu, a blocked site, and so on) are in `crawler_test_observations.md`.

## 100-restaurant manual test (Nov 27 2026)

A hand-picked sample of 100 NYC restaurants, chosen to cover many website and menu formats. It is not a random sample and uses temporary IDs, not real CAMIS values. The input is `data/pilot_restaurants_100_ready.csv`.

- Run ID `pilot_100_v1`, 8 workers. Detector 1.2 first, then re-extracted with 1.3 on Dec 3 from the same saved pages.
- Crawling took about 2 minutes 30 seconds for the last invocation (76 newly crawled restaurants and 24 skipped as already done). Extraction of all 100 took about 47 seconds.

| Metric | Count |
|---|---|
| Total restaurants | 100 |
| Websites retrieved | 87 |
| Completed extractions | 85 |
| Not evaluated | 15 |
| Menu candidates retrieved | 65 |
| Homepage inaccessible | 13 |
| No menu links found | 12 |
| External platform found | 10 |
| Duplicate pages identified | 12 |
| Unexpected processing failures | 0 |

Signals among the 85 completed extractions:

| Signal | v1.2 restaurants | v1.3 restaurants | v1.3 share |
|---|---|---|---|
| Explicit allergen disclosures | 9 | 9 | 10.6% |
| Named allergens | 55 | 55 | 64.7% |
| Dietary labels | 42 | 47 | 55.3% |
| Instructions to notify staff | 7 | 12 | 14.1% |
| Cross-contact warnings | 10 | 10 | 11.8% |

Version 1.3 found dietary labels and allergy instructions in five more restaurants each. Spot checks of the saved text confirmed the new dietary tags at one bakery and the new allergy instructions at one pizzeria. More detections do not by themselves show better accuracy. Counts can include repeated text within or across pages.

## Random-sample runs

The 1,000 and 6,000 restaurant runs (see `run_log.md`) were checked for consistency, not accuracy:

- Every crawl job has exactly one outcome file, and the counts reconcile: 6,000 restaurants = 4,674 crawlable + 1,177 no website + 147 not an own site + 2 API errors for run 2.
- The two independent samples agree on the own-site share (80% and 78%), the scored share (60% and 59%) and the chain share (17.9% and 17.7%).
- Re-extraction with `cryptography` installed fixed encrypted PDFs. One oversized PDF still fails with a pypdf stream limit warning.

## Manual review of 40 restaurants

A sheet of 40 restaurants from the first run was generated for checking by hand (`manual_review/review40.csv` in the `seed7_n1000` run folder, not committed). Each row has the website Places returned, the score, and blank columns for the reviewer: `site_correct`, `score_correct`, `true_score` and `notes`. The verdicts are not filled in yet. Once they are, add the share with the correct website, the share with the correct score, and what the misses were, here.

## Still not validated

- The share of Places matches that are the right restaurant.
- The false negative rate: restaurants that publish allergen information in a form the crawler could not read.
- The false positive rate from negations and ingredient words (see `limitations.md`).
