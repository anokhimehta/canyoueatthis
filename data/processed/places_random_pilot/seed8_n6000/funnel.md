Restaurants in the sample: 6000

### Step 1: what Google Places returned

| Result | Restaurants | Share |
|---|---|---|
| own_site | 4674 | 78% |
| ordering_or_booking | 27 | 0% |
| social_or_listing | 120 | 2% |
| none | 1167 | 19% |
| no_result | 10 | 0% |
| api_error | 2 | 0% |

### Step 2: crawl and extract

| Step | Crawl groups | Restaurants | Share of restaurants crawled |
|---|---|---|---|
| Crawled (own site) | 3866 | 4674 | 100% |
| Homepage retrieved | 3423 | 4158 | 89% |
| Menu pages found | 2317 | 2980 | 64% |
| Extraction completed | 3411 | 4146 | 89% |
| Explicit disclosure or allergen labels | 808 | 1111 | 24% |

Restaurants that share a crawl with another restaurant: 1024
Explicit disclosure or allergen labels = at least one match in allergen_disclosure or allergen_labels.

### Step 3: signals among completed extractions

| Signal | Crawl groups | Restaurants | Share of restaurants |
|---|---|---|---|
| allergy_instructions | 241 | 324 | 8% |
| allergen_disclosure | 222 | 409 | 10% |
| named_allergens | 2417 | 3063 | 74% |
| allergen_labels | 731 | 965 | 23% |
| dietary_labels | 1191 | 1437 | 35% |
| cross_contact | 129 | 314 | 8% |
| nothing at all | 925 | 981 | 24% |

### Step 4: Allergen Information Score

| Score | Restaurants | Share of sample |
|---|---|---|
| 0 | 360 | 6% |
| 1 | 5 | 0% |
| 2 | 94 | 2% |
| 3 | 1955 | 33% |
| 4 | 1111 | 19% |
| N/A | 2475 | 41% |

### Where restaurants dropped out

Not crawled, by reason (restaurants):

- no_website: 1177
- not_own_site: 147
- api_error: 2

Crawl outcome (crawl groups):

- ok: 3423
- site_broken: 117
- http_429: 114
- blocked_by_robots: 87
- http_404: 68
- http_403: 46
- http_500: 5
- http_526: 2
- http_503: 2
- http_406: 1
- http_522: 1

Menu discovery for retrieved homepages (crawl groups):

- menu_candidates_retrieved: 2317
- no_menu_links_found: 883
- external_platform_found: 164
- menu_links_unavailable: 59

Detector versions used: 1.6 (4146)
