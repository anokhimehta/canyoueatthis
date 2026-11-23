ideally for each website we want one total record:
- website
- menu/allergen pages
- raw text

Step 0: Test with handpicked 3-5 restaurants first
If there's any restaurants we are familiar with we can pick one or two of those to test the flow first
Ideas:
- Miss Ada

---

## Can You Eat Here? Crawl and Extract Guide

This guide explains the crawl and extract code in `src/` and how to run it on one restaurant or on a list. Nothing about a specific restaurant is written into the code. Restaurants are inputs.

### How the code is organized

| File | Job |
|---|---|
| `src/config.py` | All settings in one place: delay, user agent, folders, menu keywords, allergen patterns |
| `src/fetch.py` | Downloads one URL politely (checks robots.txt) and returns a plain status |
| `src/find_links.py` | Finds links on a saved homepage that look like menu or allergen pages |
| `src/crawl.py` | Crawls one restaurant: the homepage, then the menu pages it links to |
| `src/extract.py` | Turns saved pages into text and counts allergen language |
| `src/cli.py` | The commands you type. The only file that deals with command-line options |
| `tests/` | Checks that use small saved pages, so no internet is needed |

Crawling and extracting are separate on purpose. Once pages are saved, you can change the detector and rerun the analysis as many times as you like without hitting a restaurant's website again.

### Setup (one time)

See the Setup section of the main README for the virtual environment, then:

```
pip install -r requirements.txt
```

Run every command below from the project folder (the one that contains `src/`).

### Crawl one restaurant

```
python src/cli.py crawl --camis test_smor --name "Smor" --url https://www.smornyc.com/
```

- `--camis` is the restaurant ID. For a quick test you can use any label with no spaces, such as `test_smor`. For real restaurants use the real CAMIS so results link back to the data.
- It saves the homepage, then follows menu or allergen links up to two clicks away (a menu hub page, then the menus it links to). It saves at most eight pages beyond the homepage and never fetches the same URL twice. Both limits are in `src/config.py`.

### Crawl from a list

Make a CSV with the columns `camis`, `name`, `url`. There is an example in `data/test_restaurants.csv`.

```
python src/cli.py crawl --table data/test_restaurants.csv              # every restaurant in the file
python src/cli.py crawl --table data/test_restaurants.csv --camis test_smor   # just one of them
python src/cli.py crawl --table data/test_restaurants.csv --limit 1     # the first one only
```

- A blank `url` is recorded as `no_website` and nothing is fetched.
- A restaurant that already has results is skipped, so a stopped batch can be restarted. Add `--force` to crawl it again. Note that a failed crawl (for example a network problem) also counts as finished, so use `--force` to retry those.
- The `url` column will later be filled in automatically by the Google Places lookup. Nothing in the crawler changes when that happens.

### Headless browser (for JavaScript menus)

Some sites build the menu in the browser, so a plain download only gets an empty shell (Torrisi). The crawler handles this on its own:

1. It crawls normally first.
2. If a saved page looks like an empty shell (tabs with no dishes in them, or almost no text but several scripts), it crawls that restaurant again in a headless browser and keeps that version. The browser removes cookie pop-ups and clicks each in-page tab (Dinner, Lunch, ...) to read its dishes.
   A thin page is ignored when the crawl already saved a PDF menu or 3,000+ characters of text elsewhere, because it is probably just a doorway to those pages. Empty tabs always count.
3. The result file records what happened: `render.needed`, `render.used`, `render.helped` (the browser found clearly more text), the reasons per page, and any error.

```
playwright install chromium     # one time
python src/cli.py crawl --camis test_torrisi --name Torrisi --url https://torrisinyc.com/
python src/cli.py crawl ... --render always    # every page in the browser
python src/cli.py crawl ... --render never     # plain downloads only
python src/cli.py summary                      # how many restaurants needed a browser
```

Without Playwright installed the crawl still runs. Restaurants that would need a browser are marked `needs browser but it did not run`, so you can count them and rerun later. PDFs always use the normal download. Code is in `src/render.py`; thresholds are in `src/config.py`.

### What a crawl saves

- `data/raw/<camis>/page_0.html` is the homepage. `page_1.html`, `page_2.html`, and so on are the menu pages it linked to. A PDF is saved as `.pdf`.
- `data/outcomes/<camis>.json` is a record of what happened: the outcome, each page's URL and status, the ordering or booking platforms found (Resy, Toast, Square, and so on), and when the crawl ran.

| Outcome | Meaning | What to do |
|---|---|---|
| `ok` | Homepage downloaded | Run extract |
| `no_website` | The URL was blank | Record it as a finding |
| `blocked_by_robots` | The site asks crawlers to stay out | Do not work around it. Record it as a finding |
| `site_broken` | Timed out or could not connect | Open the site in a browser to see if it works for you. Could also be your own connection |
| `http_403`, `http_404`, etc. | The server refused or the page does not exist | Check the URL, then record it if it is truly broken |

### Look for allergen language

```
python src/cli.py extract --camis test_smor test_missada
```

It reads every saved HTML page for that restaurant together and prints:

```
test_missada
  Text length: 12193 characters
  Mentions allergies / tells you to ask staff: YES (7 matches)
  Names specific allergens: YES (27 matches)
  Per-dish tags (GF, DF, V, vegan...): YES (103 matches)
  Cross-contamination warning: YES (2 matches)
```

- **Text length** tells you whether the menu is on the pages. A few thousand characters or more means real content. Under about 1,000 usually means a mostly empty page or one built with JavaScript.
- Files that are not HTML (such as PDFs) are listed as "could not read", so a PDF menu shows up as a finding instead of silently becoming "no info".

### Case-by-case: what you might see

1. **Menu is on the homepage (Miss Ada).** Large text, sensible signals. No menu links are followed.
2. **Menu is on another page (Smor).** The homepage alone shows nothing, but the crawler now follows the menu links and saves those pages too. Check `page_1.html` and onward.
3. **Menu is a PDF.** The PDF is saved, but extract cannot read it yet. It is reported as "could not read".
4. **Menu is an image.** Nothing readable. Record it as "menu is an image".
5. **Page is blank when fetched (JavaScript site).** Text length is tiny even though the site looks full in a browser. Needs a browser-based crawler, which we do not have yet.
6. **No website, or only Instagram or Facebook.** Leave the `url` blank, or note it in your test list.

For every case, jot down what happened in `docs/test_observations.md`. The failure cases are part of the results, not noise.

### Changing settings

Everything adjustable lives in `src/config.py`: the delay between requests, the timeout, how many menu pages to follow, the words that make a link look like a menu, the list of ordering platforms, and the allergen patterns. Change it there and every script picks it up.

### Tests

```
python -m unittest discover -s tests -v
```

These run against small saved pages in `tests/fixtures/`, with no internet. Run them after changing any code. If you change a keyword on purpose and a test fails, update the expected number in the test.

### Known limits
- Links are followed up to two clicks from the homepage, with at most eight pages saved. A menu three clicks deep, or beyond the page cap, is missed.
- Menu links built with JavaScript are not seen. PDFs and image menus are not read.
- Keyword counts include dish names. For example, "egg" and "fish" can match menu items, not allergen statements. Read matches in context before trusting them.
- If a site's robots.txt cannot be read, we treat the site as allowed. If robots.txt itself is refused with a 401 or 403, we stay out.
- If two locations (two CAMIS) share one website, the site is crawled once for each.
- There is no scoring yet. The report shows which kinds of language were found.

### Etiquette and safety
- Do not remove the delay or the user-agent string.
- Do not try to get around a `blocked_by_robots` result.
- Test one restaurant at a time before running a list.

### Stretch goals
- Count dietary tags that are not allergies (vegetarian, vegan) as their own signal. For now the focus is allergy information only. Bracketed per-dish allergen tags such as `[Dairy, Gluten]` are already counted as per-dish tags.

### Next planned steps
1. Google Places lookup to find each restaurant's website.
2. PDF text extraction, then a headless browser for JavaScript sites.
3. A rule that separates dish names from real allergen statements.
4. A pilot of about 100 restaurants, with hand-labeled examples to check accuracy.
5. Scoring.
