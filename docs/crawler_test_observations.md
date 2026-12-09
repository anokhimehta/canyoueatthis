# Crawler test observations

Single-restaurant crawl and extract tests. Labels like `test_smor` are made up, not real CAMIS IDs. Counts are from the detector version in use at the time of each test (see `detector.md`).

## Miss Ada
- https://www.missadanyc.com/ (`test_missada`)
- Menu inline on homepage, plain text, no link following needed
- 12,193 chars. Allergy mentions 7, named allergens 24, per-dish tags 103, cross-contamination 2
- GF/DF/V tags plus a cross-contamination disclaimer (checked in context)
- Nav links are same-page anchors
- Open question: named allergens count (24) likely includes dish names, not just the disclaimer

## Smor
- https://www.smornyc.com/ (`test_smor`)
- Homepage has no menu (2,251 chars, all signals no). Menus on `/new-york-menu/` and `/brooklyn-menu/`
- Homepage-only crawl gave a false negative; fixed by following links
- All pages: 19,531 chars. Allergy mentions 0, named allergens 43, per-dish tags 11, cross-contamination 0
- Still to check:
  - Are the 43 named-allergen matches real labels or just dish names/ingredients?
  - What are the 11 per-dish tag matches (GF/DF/V tags, the word "vegan", stray letters)?
  - Compare against the menu pages in a browser
- Outbound: Resy, Square

## Bungalow
- https://www.bungalowny.com/ (`test_bungalow`)
- Homepage links to `/menu-landing`, a hub that links to `/menu` (dinner) and `/cocktail-menu`
- First crawl stopped at the hub (7,515 chars). Missed the real menu
- After two-click crawling: 21,858 chars. Allergy mentions 0, named allergens 68, per-dish tags 37, cross-contamination 0
- 37 tags = 33 bracketed allergen tags like `[Dairy, Egg, Gluten]` + 4 "vegan"
- Menu is plain server-sent text, no browser needed
- No general allergy statement

## Golden Diner
- https://www.goldendinerny.com/ (`test_goldendiner`)
- Homepage links to `/menu`, a hub that links to 4 PDFs (breakfast/lunch, dinner, drinks, catering)
- PDFs saved but unreadable. Text 2,580 chars, all signals no
- All "no" here means unreadable, not "no allergen info"
- Needs PDF text extraction

## Torrisi
- https://torrisinyc.com/ (`test_torrisi`)
- Menu is JS tabs (Radix) with empty panels. Plain crawl: 3,335 chars, all no. Unreadable, not "no info"
- `--render always` fixed it (now automatic, see crawler.md): cookie banner removed, 7 tabs clicked (Dinner, Lunch, Dessert, Wine list, Cocktails, Thanksgiving, Christmas). 14,949 chars
- All signals no. Menu is dish names + prices only, no descriptions, no allergen words
- Real "no allergen info" result, now separate from "could not read"
- Still to check: dish names that are allergens (Almond Cheesecake, Clams) are not caught by the detector. Fine for now, matters for scoring
- Still to check: how many restaurants need `--render` (measure in the 100-restaurant manual test)


## The Munchies
- https://the-munchies.shop/ (`test_munchies`)
- Not the restaurant's own site. It is a listing page (reviews, "Add Your Place", "View Menu")
- 1 page, 8,168 chars. Only match: "Vegan options" in an amenities list. Not a dish tag
- Open question: Google Places may return listing sites like this. Need a rule to spot them

## BCD Tofu House
- https://www.bcdtofuhouse.com/ (`test_bcd_tofu`)
- 9 pages. Real menu found (`/view-the-menu`). FAQ page has no allergy text
- 6 of the 9 pages are `/food/<id>` pages with identical text. They use up the 8-page cap
- Named allergens 7, all "Soy Bean Cold Noodle" (a dish name), and counted again on each duplicate page
- Needs content-hash dedup (since built)

## Win Son Bakery
- https://winsonbrooklyn.com/bakery (`test_win_son`)
- 2 pages. Homepage is short (612 chars) but real. `/bakery/menu` found, 3,963 chars
- Real disclosure: "please inform us if you have a food allergy", plus a key (v, vg, gf, * = can be made as)
- Per-dish tags like `(v vg)` and `(v)(gf*)` are lowercase in parentheses. Not detected. Only the key text counted (2)
- Named allergens 17, mostly dish names (egg, sesame, soy sauce, fish sauce)
- Dinner and brunch menus live under `/restaurant/`, not reached from `/bakery`. Needs section discovery (since built)

## Auto render (13 restaurants, after merging the dedup and section-discovery changes)
- Before the fix: 5 of 13 flagged. After: 1 of 13 (Torrisi, empty tab panels), browser used, found more text
- Golden Diner, Theodora, Kebab Aur Sharab: thin pages that link to PDFs. Browser added nothing. Correctly skipped now
- Win Son was a wrong call. The browser DID help: it exposed `/restaurant/dinner` (+3.6k chars, named allergens 36 vs 19). Skipping the browser lost that page
- Real cause was in the crawler, not the browser. See next section. Fixed in the crawler so no browser is needed

## Merged-run findings
- Golden Diner, Theodora, Kebab Aur Sharab: menus are PDFs, now read (Golden Diner PDFs 10 named allergens, 16 dietary labels each)
- BCD Tofu: 5 of 9 pages are duplicates. Counts now ignore them. The page budget is still spent on them
- Hangawi: guessed paths (`/menus/dinner`, `/brunch`, `/lunch`) return the homepage. 4 of 6 pages are duplicates. Cause: the section check looked at the whole URL, and the host `hangawirestaurant.com` contains "restaurant". Now checks the path only
- Win Son: the dinner page was never fetched. Cause: guessed paths under `/bakery/menu` (all 404) used up 4 of the 8 page slots before `/restaurant` was probed. Now only section pages (`/restaurant`, `/bakery`) are probed, and only saved pages count toward the cap (max 14 addresses tried)
- Win Son: dinner page found via section link. The notice "please inform us if you have a food allergy" is NOT detected (old `allerg` catch-all was removed). Open: add patterns for "inform us / tell us ... allergy"
- Win Son page_1 "explicit disclosure" is real: "salad contains soy"

## Takeaways
- Menus are often one click deeper than the homepage (hub pages). Fixed with two-click crawling
- PDF and JavaScript menus are unreadable for now. Keep them separate from true "no allergen info"
- Per-dish bracketed allergen tags (Bungalow) are real labeling and are now detected
- Keyword matches can be dish names, not labels. Eggplant was matching "egg", now fixed
