# Test observations

Single-restaurant crawl and extract tests. Labels like `test_smor` are made up, not real CAMIS IDs. Counts are from the current detector.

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
- Menu section is tabs with empty panels. Dishes load via JavaScript
- "Menu" link is `/#menu`. `?menu=dinner` is added by JS, loading it directly returns only the shell
- 3,335 chars, all signals no. Unreadable, not "no info"
- Needs a headless browser (Playwright). Implement later
- Measure how common this is in the 100-restaurant pilot

## Takeaways
- Menus are often one click deeper than the homepage (hub pages). Fixed with two-click crawling
- PDF and JavaScript menus are unreadable for now. Keep them separate from true "no allergen info"
- Per-dish bracketed allergen tags (Bungalow) are real labeling and are now detected
- Keyword matches can be dish names, not labels. Eggplant was matching "egg", now fixed
