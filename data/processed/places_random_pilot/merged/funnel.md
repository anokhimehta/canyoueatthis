Restaurants in the sample: 7000

### Step 1: what Google Places returned

| Result | Restaurants | Share |
|---|---|---|
| own_site | 5479 | 78% |
| ordering_or_booking | 30 | 0% |
| social_or_listing | 136 | 2% |
| none | 1341 | 19% |
| no_result | 12 | 0% |
| api_error | 2 | 0% |

### Step 2: crawl and extract

| Step | Crawl groups | Restaurants | Share of restaurants crawled |
|---|---|---|---|
| Crawled (own site) | 4596 | 5479 | 100% |
| Homepage retrieved | 4070 | 4864 | 89% |
| Menu pages found | 2747 | 3449 | 63% |
| Extraction completed | 4055 | 4849 | 89% |
| Explicit disclosure or allergen labels | 965 | 1281 | 23% |

Restaurants that share a crawl with another restaurant: 1121
Explicit disclosure or allergen labels = at least one match in allergen_disclosure or allergen_labels.

### Step 3: signals among completed extractions

| Signal | Crawl groups | Restaurants | Share of restaurants |
|---|---|---|---|
| allergy_instructions | 284 | 368 | 8% |
| allergen_disclosure | 268 | 456 | 9% |
| named_allergens | 2894 | 3592 | 74% |
| allergen_labels | 874 | 1120 | 23% |
| dietary_labels | 1409 | 1667 | 34% |
| cross_contact | 150 | 336 | 7% |
| nothing at all | 1073 | 1129 | 23% |

### Step 4: Allergen Information Score

| Score | Restaurants | Share of sample |
|---|---|---|
| 0 | 400 | 6% |
| 1 | 5 | 0% |
| 2 | 120 | 2% |
| 3 | 2314 | 33% |
| 4 | 1281 | 18% |
| N/A | 2880 | 41% |

### Where restaurants dropped out

Not crawled, by reason (restaurants):

- no_website: 1353
- not_own_site: 166
- api_error: 2

Crawl outcome (crawl groups):

- ok: 4070
- site_broken: 132
- http_429: 131
- blocked_by_robots: 109
- http_404: 86
- http_403: 55
- http_500: 7
- http_526: 2
- http_503: 2
- http_406: 1
- http_522: 1

Menu discovery for retrieved homepages (crawl groups):

- menu_candidates_retrieved: 2747
- no_menu_links_found: 1061
- external_platform_found: 198
- menu_links_unavailable: 64

Detector versions used: 1.6 (4849)
