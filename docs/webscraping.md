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

This guide explains the two starter scripts, `src/crawl.py` and `src/extract.py`, and how to test them on one restaurant at a time. Both are early versions. They only look at a restaurant's homepage for now.

### What the two scripts do

| Script | Job | Input | Output |
|---|---|---|---|
| `src/crawl.py` | Download a restaurant's homepage politely and record whether it worked | CAMIS, restaurant name, website URL | `data/raw/<camis>/homepage.html` and `data/outcomes/<camis>.json` |
| `src/extract.py` | Turn the saved HTML into plain text and check it for allergen language | The saved `homepage.html` | A printed report |

They are kept separate on purpose. Once a page is saved, you can rerun or change the text analysis as many times as you like without hitting the restaurant's website again.

### Setup (one time)

See the Setup section of the main README for the virtual environment, then:

```
pip install -r requirements.txt
```

Run all commands from the project folder (the one that contains `src/` and `data/`).

### Testing a new restaurant

#### Step 1: Get the three inputs
- **CAMIS**: the restaurant's ID in the NYC DOHMH inspection data. For a quick test you can use any label with no spaces, such as `test_missada`.
- **Name**: the restaurant's name.
- **URL**: the restaurant's own website (not Yelp or Instagram).

#### Step 2: Edit the last line of `src/crawl.py`
```python
print(crawl_one(camis="test_missada", name="Miss Ada", url="https://www.missadanyc.com/"))
```
Change the three values, save, then run:
```
python src/crawl.py
```

#### Step 3: Check the crawl result
The script prints a small dictionary. Look at `homepage_status`:

| Status | Meaning | What to do |
|---|---|---|
| `ok` | Homepage downloaded and saved | Go to Step 4 |
| `blocked_by_robots` | The site's robots.txt asks crawlers not to fetch this page | Do not work around it. Record it as a finding |
| `site_broken` | Timed out or could not connect | Open the site in a browser to see if it works for you |
| `http_403`, `http_404`, etc. | The server refused or the page does not exist | Check the URL, then record it if it is truly broken |

Also confirm that `data/raw/<camis>/homepage.html` exists and that the outcome file `data/outcomes/<camis>.json` was written.

#### Step 4: Point `src/extract.py` at the saved file
At the bottom of `extract.py`, change the path to match your CAMIS or label:
```python
path = Path("data/raw/test_missada/homepage.html")
```
Then run:
```
python src/extract.py
```

#### Step 5: Read the report
```
Text length: 12193 characters

Mentions allergies / tells you to ask staff: YES (7 matches)
Names specific allergens: YES (27 matches)
Per-dish tags (GF, DF, V, vegan...): YES (103 matches)
Cross-contamination warning: YES (2 matches)
```

- **Text length** tells you whether the menu is on the page. A few thousand characters or more means real content. Under about 1,000 usually means the page is mostly empty or built with JavaScript.
- **The four lines** tell you which kinds of allergen language appear.

### Case-by-case: what you might see

**1. Menu is on the homepage (like Miss Ada).** Text length is large and the signals look sensible. This is the case the scripts handle best today.

**2. Menu is on another page (`/menu`, a separate link).** The homepage text will be small, or will show no menu content. The scripts do not follow links yet. Write it down as "menu on a separate page" and open the site to find the link. A link finder is the planned next piece.

**3. Menu is a PDF or an image.** The homepage may only have a link or picture. The scripts cannot read PDFs or images yet, so record it as "menu is PDF/image."

**4. Page is blank when fetched (JavaScript site).** Text length is tiny even though the site looks full in a browser. Record it as "needs a browser-based crawler."

**5. No website, or only Instagram/Facebook.** There is nothing to crawl. Record it as "no website" or "social only."

**6. Chain restaurant with a dedicated allergen page.** The homepage may not include it. Open the site, find the allergen page, and note its URL.

For every case, jot down what happened in a shared sheet. The failure cases are part of the results, not noise.

### Known limits of the current version
- Only the homepage is fetched and analyzed. Menu links, PDFs, and image menus are not followed or read.
- Keyword counts can include dish names. For example, "egg" and "fish" can match menu items, not allergen statements. Count a hit as a disclosure only after reading it in context.
- `\bV\b` and similar short tags are case-sensitive on purpose, but can still match stray letters.
- No scoring yet. The report only shows which kinds of language were found.
- If robots.txt cannot be read, the script assumes crawling is allowed. Decide as a team if you want that to be stricter.
- The crawler waits 2 seconds after each site. Keep that delay.

### Etiquette and safety
- Do not remove the delay or the user-agent string.
- Do not try to get around a `blocked_by_robots` result.
- Test one restaurant at a time until the full pipeline is ready.

### Next planned steps
1. Link finder: find menu and allergen links on the homepage and fetch them.
2. Loop over a handful of handpicked restaurants, then about 100.
3. PDF text extraction, then optional OCR for image menus.
4. Scoring, once the extraction is solid.
