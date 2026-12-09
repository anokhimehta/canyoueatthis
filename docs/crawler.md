# Crawler and extraction guide

How the crawl and extract code in `src/` works, with examples for one restaurant and for a list. Nothing about a specific restaurant is written into the code: restaurants are inputs. For the full end-to-end run, see the README.

## How the code is organized

| File | Job |
|---|---|
| `src/config.py` | All settings in one place: delay, user agent, folders, menu keywords, allergen patterns, limits |
| `src/fetch.py` | Downloads one URL politely (checks robots.txt) and returns a plain status |
| `src/find_links.py` | Finds links on a saved homepage that look like menu or allergen pages |
| `src/crawl.py` | Crawls one restaurant: the homepage, then the menu pages it links to. Also runs batches with several workers |
| `src/render.py` | Headless browser rendering for menus built by JavaScript |
| `src/extract.py` | Turns saved pages (HTML and PDF) into text and counts allergen language |
| `src/database.py` | SQLite storage for crawl and extraction results |
| `src/cli.py` | The `crawl`, `extract`, `summary` and `clean` commands. The only file that deals with command-line options |
| `tests/` | Checks that use small saved pages, so no internet is needed |

Crawling and extracting are separate on purpose. Once pages are saved, the detector can change and extraction can be rerun without visiting a restaurant's website again.

## Crawl one restaurant

```bash
python src/cli.py crawl --camis test_smor --name "Smor" --url https://www.smornyc.com/
```

- `--camis` is the restaurant ID. For a quick test any label with no spaces works, such as `test_smor`. For real restaurants use the real CAMIS so results link back to the data.
- It saves the homepage, then follows menu or allergen links up to two clicks away (a menu hub page, then the menus it links to). It saves at most 8 pages beyond the homepage and tries at most 14 addresses, and it never fetches the same URL twice. The limits are `MAX_LINKED_PAGES`, `MAX_ADDRESSES_TRIED` and `MAX_LINK_DEPTH` in `src/config.py`.

## Crawl from a list

Make a CSV with the columns `camis`, `name` and `url` (optional: `borough`, `cuisine`, `zip_code`). An example is `data/test_restaurants.csv`.

```bash
python src/cli.py crawl --table data/test_restaurants.csv                    # every restaurant in the file
python src/cli.py crawl --table data/test_restaurants.csv --camis test_smor  # just one of them
python src/cli.py crawl --table data/test_restaurants.csv --limit 1          # the first one only
python src/cli.py crawl --table crawl_table.csv --run-id my_run --workers 16 # many at once
```

- A blank `url` is recorded as `no_website` and nothing is fetched.
- A restaurant that already has a completed crawl for the same run ID is skipped, so a stopped batch can be restarted with the same command. Add `--force` to crawl it again. A failed crawl (for example a network problem) also counts as completed, so use `--force` to retry those.
- `--workers N` crawls N restaurants at the same time. Restaurants that share a website domain are crawled one after another inside the batch, to avoid sending simultaneous requests to the same site. If one restaurant fails, the rest continue.
- The crawler waits `DELAY_SECONDS` after each request and checks robots.txt first. Do not remove the delay or the user-agent string.

## Headless browser (JavaScript menus)

Some sites build the menu in the browser, so a plain download only gets an empty shell. The crawler handles this on its own:

1. It crawls normally first.
2. If a saved page looks like an empty shell (tabs with no dishes in them, or almost no text but several scripts), it crawls that restaurant again in a headless browser and keeps that version. The browser removes cookie pop-ups and clicks each in-page tab (Dinner, Lunch, ...) to read its dishes. A thin page is ignored when the crawl already saved a PDF menu or 3,000 or more characters of text elsewhere, because it is probably only a doorway to those pages. Empty tabs always count.
3. The result file records what happened: whether the browser was needed, used, and helped (it found clearly more text), the reasons per page, and any error.

```bash
playwright install chromium     # one time
python src/cli.py crawl ... --render auto      # default: use the browser when needed
python src/cli.py crawl ... --render always    # every page in the browser
python src/cli.py crawl ... --render never     # plain downloads only
python src/cli.py summary --run-id my_run      # how many restaurants needed or used a browser
```

Without Playwright installed the crawl still runs. Restaurants that would need a browser are marked as needing one, so they can be counted and rerun later. PDFs always use the normal download. The thresholds are in `src/config.py` (`RENDER_*`).

## What a crawl saves

- Pages: `data/raw/<RUN_ID>/<crawl_id>/<camis>/page_0.html` is the homepage; `page_1.html`, `page_2.html` and so on are the menu pages it linked to. A PDF is saved as `.pdf`.
- Outcome: `data/outcomes/<RUN_ID>/<crawl_id>/<camis>.json` records the outcome, each page's URL and status, how each page was found, the ordering or booking platforms found (Resy, Toast, Square and so on), whether the browser was used, and when the crawl ran.
- Database: the same information goes into `data/database/restaurants.db` (see `data.md`).

### Crawl outcomes

| Outcome | Meaning | What to do |
|---|---|---|
| `ok` | Homepage downloaded | Run extract |
| `no_website` | The URL was blank | Record it as a finding |
| `blocked_by_robots` | The site's robots.txt asks crawlers to stay out | Do not work around it. Record it as a finding |
| `site_broken` | Timed out or could not connect | Open the site in a browser to check; could also be a local connection problem |
| `http_403`, `http_404`, `http_429`, `http_5xx` | The server refused, the page does not exist, the site rate-limited the crawl, or it had an error | Check the URL. A `429` may succeed on a later, slower retry |

### Menu discovery status

Recorded for every crawl, and used by the score (`scoring.md`):

| Status | Meaning |
|---|---|
| `menu_candidates_retrieved` | At least one page that looked like a menu was downloaded |
| `menu_links_unavailable` | Menu-looking links were found but none could be downloaded |
| `external_platform_found` | No menu pages, but the site links to an ordering or booking platform |
| `no_menu_links_found` | The homepage was read but no menu links were found |
| `homepage_inaccessible` | The homepage could not be downloaded, so nothing was discovered |

## Extract

```bash
python src/cli.py extract --camis test_smor test_missada          # by ID
python src/cli.py extract --table crawl_table.csv --run-id my_run # a whole list
```

It reads every saved HTML and PDF page for each restaurant, counts the signals described in `detector.md`, and saves the results to the database and to `data/processed/<RUN_ID>/`. The terminal shows progress and a short summary. Full per-restaurant details go to `extract_log.txt` in that folder, and PDF and font warnings go to `extract_warnings.txt` (add `--verbose` to print everything). The `--run-id` must match the one used for the crawl.

Extraction needs only the saved pages, so it can be repeated after a detector change without crawling again.

## Case by case: what you might see

1. **Menu is on the homepage.** Large text, sensible signals, no menu links followed.
2. **Menu is on another page.** The homepage alone shows nothing, but the crawler follows the menu links and saves those pages too. Check `page_1.html` onward.
3. **Menu is a PDF.** It is saved and read with pypdf. An image-only PDF has no text and is reported as unreadable.
4. **Menu is an image.** Nothing readable. Record it as a limit, not as "no information".
5. **Page is blank when downloaded (JavaScript site).** Text length is tiny even though the site looks full in a browser. The headless browser step is meant for this.
6. **No website, or only Instagram or Facebook.** Left uncrawled and counted in the funnel.

For every case worth remembering, add a note to `crawler_test_observations.md`. Failures are part of the results.

## Changing settings

Everything adjustable lives in `src/config.py`: the delay between requests, the timeout, how many menu pages to follow, the words that make a link look like a menu, the list of ordering platforms, and the allergen patterns. Change it there and every script picks it up.

## Known limits

- Links are followed up to two clicks from the homepage, with at most 8 pages saved. A menu three clicks deep, or past the page cap, is missed.
- Menu links built entirely by JavaScript are only seen when the browser step runs.
- Image-only menus and image-only PDFs are not read.
- Keyword counts include dish names (for example "egg" or "fish" can match menu items). Read matches in context before trusting them.
- If a site's robots.txt cannot be read, the site is treated as allowed. If robots.txt itself is refused with a 401 or 403, the crawler stays out.
- A brand with several locations is crawled once per website (see the grouping step in `scripts.md`), and for chains the crawl may start from one store's page, not the main page.
- One slow site can take many minutes, since a worker cannot shorten a single site's crawl.

The consolidated list of data-quality issues is in `limitations.md`.

## Etiquette and safety

- Do not remove the delay or the user-agent string.
- Do not try to get around a `blocked_by_robots` result.
- Test one restaurant, then a small slice, before running a full list.
