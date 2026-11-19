# Test observations

Notes from running the crawl and extract scripts on individual restaurants, one at a time. Each entry records what we ran, what came out, and what it tells us about the pipeline. Add new restaurants as we test them.

Test labels (the `camis` value) are made up, in the form `test_<name>`, and are not real CAMIS IDs.

## Miss Ada

- **URL:** https://www.missadanyc.com/
- **Label:** `test_missada`
- **Page crawled:** homepage
- **Results:** text length 12,193. Allergy mentions: yes (7). Named allergens: yes (27). Per-dish tags: yes (103). Cross-contamination warning: yes (2).
- **Observations:**
  - The whole menu is on the homepage as plain text, so `requests` is enough. No link following was needed.
  - Items carry GF, DF, and V tags, and there is a disclaimer about cross-contamination. By our draft 0 to 4 scale this would be a high score.
  - We checked the cross-contamination matches in context, and both were the real disclaimer text.
  - The nav links are anchors on the same page, not separate pages.
- **Open questions:** the "named allergens" count likely includes dish names as well as the disclaimer.

## Smor, homepage

- **URL:** https://www.smornyc.com/
- **Label:** `test_smor_home`
- **Page crawled:** homepage
- **Results:** text length 2,251. All four signal lines: no.
- **Observations:**
  - The homepage has navigation, hours, and booking links, but no menu items.
  - The menus are on separate pages, one per location (East Village and Clinton Hill), linked from the homepage.
  - A homepage-only crawl scores this restaurant as having no allergen information. This is a false negative, and it is the main reason we need a link finder.
  - Reservations go through Resy, and gift cards through Square. These are outbound links we would record but not crawl.

## Smor, East Village menu page

- **URL:** https://www.smornyc.com/new-york-menu/
- **Label:** `test_smor_ev`
- **Page crawled:** the menu page, fetched directly
- **Results:** text length 8,527. Allergy mentions: no. Named allergens: yes (18). Per-dish tags: yes (6). Cross-contamination warning: no.
- **Observations:**
  - The menu is inline text on this page, so `requests` can read it.
  - There is no allergy statement or cross-contamination warning in the extracted text.
- **Still to check:**
  - Whether the 18 named-allergen matches are real allergen labeling or just dish names or ingredients.
  - What the 6 per-dish tag matches are (GF/DF/V tags, the word "vegan", or stray letters).
  - Compare against the page in a browser.

