# Results: final run (7,000 restaurants)

Numbers from the merged sample: run 1 (1,000 restaurants, seed 7) plus run 2 (6,000 new restaurants, seed 8), with no restaurant in both. Detector 1.6 was used for every result. The full funnels are saved next to the data:

- `data/processed/places_random_pilot/merged/funnel.md` (7,000 restaurants)
- `.../seed7_n1000/funnel.md` and `.../seed8_n6000/funnel.md`

The funnel, `results.csv` and `sample.csv` files of both runs and the merged folder are committed (added with `git add -f`, since `data/processed/` is ignored). The key numbers are also copied here. The sample is a random draw of restaurants in the study population (26,342 restaurants after the cleaning and venue rules, see `raw_restaurant_data.md`). Read it with the limits in `limitations.md` in mind: the score describes what an automatic check could find on a website, not what a restaurant does.

## Funnel

| Step | Restaurants | Share of the sample |
|---|---|---|
| In the sample | 7,000 | 100% |
| Google Places returned the restaurant's own site | 5,479 | 78% |
| Homepage retrieved | 4,864 | 69% |
| Menu pages found | 3,449 | 49% |
| Extraction completed | 4,849 | 69% |
| Has a score (0 to 4) | 4,120 | 59% |
| Explicit allergen disclosure or allergen labels (tier 4) | 1,281 | 18% |

Where the rest dropped out: 1,353 had no website in Places, 166 returned a social, listing or ordering page, 2 hit an API error, and 12 had no result. Among the crawled sites, 109 groups were blocked by robots.txt, 132 were broken, 131 rate-limited the crawl (HTTP 429), and the others returned 403, 404 or server errors.

## Allergen Information Score

| Score | Restaurants | Share of sample | Share of scored |
|---|---|---|---|
| 4 Explicit allergen disclosure | 1,281 | 18% | 31% |
| 3 Ingredient information | 2,314 | 33% | 56% |
| 2 Indirect labels | 120 | 2% | 3% |
| 1 Allergy awareness | 5 | 0.1% | 0.1% |
| 0 No allergen info detected | 400 | 6% | 10% |
| Unknown (not scored) | 2,880 | 41% | |

Always report the Unknown share next to any percentage. A restaurant is Unknown when no website was found, the crawl was blocked or failed, or nothing readable was extracted. The tier meanings and limits are in `scoring.md`.

## Signals among completed extractions (4,849 restaurants)

| Signal | Restaurants | Share |
|---|---|---|
| allergy_instructions | 368 | 8% |
| allergen_disclosure | 456 | 9% |
| named_allergens | 3,592 | 74% |
| allergen_labels | 1,120 | 23% |
| dietary_labels | 1,667 | 34% |
| cross_contact | 336 | 7% |
| nothing at all | 1,129 | 23% |

"Nothing at all" includes restaurants whose extraction completed but that have no menu candidate page, which are left Unknown (not scored 0). Use `named_allergens` with care: it matches ingredient words in dish names.

## Consistency of the two samples

The two independent draws gave similar results, which is a sign the numbers are stable.

| | Run 1 (1,000) | Run 2 (6,000) |
|---|---|---|
| Own site found | 80% | 78% |
| Has a score | 60% | 59% |
| Chain share (brand with 5 or more locations in the study population) | 17.9% | 17.7% |

## Breakdowns (merged sample, 7,000 restaurants)

"Chain" here means a brand with 5 or more restaurants in the whole cleaned study population. This definition does not depend on sample size, unlike counting how many restaurants of a brand are in the sample. Computed from `merged/results.csv` and the cleaned table. Tier 4 is shown as a share of all restaurants in the group and as a share of scored ones, because the share without a score differs a lot between groups.

| Group | Restaurants | Own site found | Has a score | Tier 4 (all) | Tier 4 (scored) |
|---|---|---|---|---|---|
| Manhattan | 2,720 | 89% | 69% | 27% | 39% |
| Brooklyn | 1,809 | 74% | 53% | 14% | 26% |
| Queens | 1,579 | 68% | 49% | 12% | 24% |
| Bronx | 639 | 64% | 49% | 10% | 20% |
| Staten Island | 250 | 88% | 69% | 17% | 25% |
| Chain (5 or more) | 1,242 | 95% | 81% | 33% | 41% |
| Not a chain | 5,758 | 75% | 54% | 15% | 28% |

Cuisines with at least 150 restaurants in the sample:

| Cuisine | Restaurants | Own site found | Has a score | Tier 4 (all) | Tier 4 (scored) |
|---|---|---|---|---|---|
| Italian | 280 | 96% | 87% | 34% | 39% |
| Pizza | 434 | 86% | 76% | 34% | 44% |
| American | 1,064 | 84% | 56% | 17% | 30% |
| Japanese | 263 | 89% | 63% | 17% | 27% |
| Coffee/Tea | 589 | 78% | 58% | 13% | 22% |
| Bakery Products/Desserts | 265 | 67% | 51% | 19% | 38% |
| Chicken | 199 | 80% | 65% | 15% | 22% |
| Mexican | 292 | 73% | 57% | 9% | 16% |
| Latin American | 308 | 57% | 40% | 6% | 16% |
| Chinese | 596 | 57% | 29% | 3% | 12% |
| Caribbean | 193 | 49% | 34% | 3% | 8% |
| Donuts | 154 | 99% | 97% | 13% | 13% |

Differences here partly reflect how many restaurants in a group have a website at all, and how many of those sites expose a menu. Chains publish allergen information more often, and also have sites that are easier to read, so the group gap mixes the two. These are descriptive counts with no significance tests or confidence intervals yet.

## Reproduce the numbers

```bash
python src/funnel.py --n 7000 --seed 0 --dir data/processed/places_random_pilot/merged
```

```bash
python src/breakdowns.py --out data/processed/places_random_pilot/merged/breakdowns.md
```

`src/breakdowns.py` produces the three breakdown tables from `merged/results.csv`, `merged/review.csv` and the cleaned table. Options: `--dir` for another run folder, `--chain-min` (default 5) and `--min-cuisine` (default 150). It also lists 3 restaurants with no borough in the cleaned data as "Unknown", which the borough table above leaves out.
