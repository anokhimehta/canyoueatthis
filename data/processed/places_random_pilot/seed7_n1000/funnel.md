Restaurants in the sample: 1000

### Step 1: what Google Places returned

| Result | Restaurants | Share |
|---|---|---|
| own_site | 805 | 80% |
| ordering_or_booking | 3 | 0% |
| social_or_listing | 16 | 2% |
| none | 174 | 17% |
| no_result | 2 | 0% |

### Step 2: crawl and extract

| Step | Crawl groups | Restaurants | Share of restaurants crawled |
|---|---|---|---|
| Crawled (own site) | 730 | 805 | 100% |
| Homepage retrieved | 647 | 706 | 88% |
| Menu pages found | 430 | 469 | 58% |
| Extraction completed | 644 | 703 | 87% |
| Explicit disclosure or allergen labels | 157 | 170 | 21% |

Restaurants that share a crawl with another restaurant: 97
Explicit disclosure or allergen labels = at least one match in allergen_disclosure or allergen_labels.

### Step 3: signals among completed extractions

| Signal | Crawl groups | Restaurants | Share of restaurants |
|---|---|---|---|
| allergy_instructions | 43 | 44 | 6% |
| allergen_disclosure | 46 | 47 | 7% |
| named_allergens | 477 | 529 | 75% |
| allergen_labels | 143 | 155 | 22% |
| dietary_labels | 218 | 230 | 33% |
| cross_contact | 21 | 22 | 3% |
| nothing at all | 148 | 148 | 21% |

### Step 4: Allergen Information Score

| Score | Restaurants | Share of sample |
|---|---|---|
| 0 | 40 | 4% |
| 1 | 0 | 0% |
| 2 | 26 | 3% |
| 3 | 359 | 36% |
| 4 | 170 | 17% |
| N/A | 405 | 40% |

### Where restaurants dropped out

Not crawled, by reason (restaurants):

- no_website: 176
- not_own_site: 19

Crawl outcome (crawl groups):

- ok: 647
- blocked_by_robots: 22
- http_404: 18
- http_429: 17
- site_broken: 15
- http_403: 9
- http_500: 2

Menu discovery for retrieved homepages (crawl groups):

- menu_candidates_retrieved: 430
- no_menu_links_found: 178
- external_platform_found: 34
- menu_links_unavailable: 5

Detector versions used: 1.6 (703)
