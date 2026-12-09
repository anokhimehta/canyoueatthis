"""Pilot: can Google Places find the right website for a random sample of restaurants?

Draws N restaurants at random from the cleaned table (only those in the study), looks each
one up in Google Places by name and address, and writes a sheet for you to check by hand.
Nothing is crawled.

By default it only draws the sample and makes NO API calls. Add --lookup to spend API calls.
Responses are cached, so rerunning does not bill again for restaurants already looked up.

Run from the project folder (after: python src/cli.py clean):
  python src/places_sample_pilot.py                       # draw the sample only, no API calls
  python src/places_sample_pilot.py --lookup --limit 3    # try 3 restaurants first
  python src/places_sample_pilot.py --lookup              # all of them
  python src/places_sample_pilot.py --score               # after filling in the review column

Output goes in data/processed/places_random_pilot/seed<S>_n<N>/ (not committed):
  sample.csv   the restaurants drawn
  review.csv   what Places returned, plus an empty `review` column to fill in
  cache/       one saved Places response per restaurant
"""
import argparse
import csv
import json
import random
import time
from collections import Counter
from pathlib import Path

import requests

import config
from places_pilot import host_of
from places_smoke import URL, load_key

OUT_ROOT = config.PROJECT_ROOT / "data" / "processed" / "places_random_pilot"

FIELDS = "places.id,places.displayName,places.formattedAddress,places.websiteUri"
SECONDS_BETWEEN_CALLS = 0.2

# Websites that are not the restaurant's own site. Checked by host name, subdomains included.
LISTING_OR_SOCIAL = [
    "facebook.com", "instagram.com", "twitter.com", "x.com", "tiktok.com", "youtube.com",
    "linktr.ee", "linkin.bio", "yelp.com", "tripadvisor.com", "business.site",
]
ORDERING_OR_BOOKING = [
    "doordash.com", "ubereats.com", "grubhub.com", "seamless.com", "postmates.com", "caviar.com",
    "toasttab.com", "chownow.com", "slicelife.com", "opentable.com", "resy.com", "exploretock.com",
    "sevenrooms.com",
]

SAMPLE_COLUMNS = ["camis", "name", "building", "street", "borough", "zipcode", "phone", "cuisine"]
# Order matters for reading: ours, then what Google found, then the cells you fill in.
RESULT_COLUMNS = [
    "name", "address", "found_name", "found_address", "found_url", "website_type",
    "review", "notes", "camis", "query",
]


# ---------- the sample ----------

def find_cleaned_table() -> Path:
    files = sorted(config.CLEANED_DIR.glob("restaurants_*.csv"))
    if not files:
        raise SystemExit(f"No cleaned table in {config.CLEANED_DIR}. Run: python src/cli.py clean")
    return files[-1]


def load_study_restaurants(path: Path) -> list:
    """Restaurants in the cleaned table that are in the study (exclude_reason is blank)."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or "exclude_reason" not in reader.fieldnames:
            raise SystemExit(f"{path} has no exclude_reason column. Re-run: python src/cli.py clean")
        return [row for row in reader if not (row["exclude_reason"] or "").strip()]


def draw_sample(rows: list, n: int, seed: int) -> list:
    """A reproducible random sample: the same rows, n and seed always give the same restaurants."""
    ordered = sorted(rows, key=lambda row: row["camis"])
    chosen = random.Random(seed).sample(ordered, min(n, len(ordered)))
    return sorted(chosen, key=lambda row: row["camis"])


def exclude_already_drawn(rows: list, sample_csv: Path) -> list:
    """Drop restaurants that are in an earlier sample.csv, so a new draw is all new restaurants."""
    with open(sample_csv, newline="", encoding="utf-8") as f:
        seen = {row["camis"] for row in csv.DictReader(f)}
    return [row for row in rows if row["camis"] not in seen]


# ---------- asking Google Places ----------

def build_query(row: dict) -> str:
    address = f"{row.get('building', '')} {row.get('street', '')}".strip()
    zipcode = (row.get("zipcode") or "").strip()
    parts = [row.get("name", ""), address, row.get("borough", ""), f"NY {zipcode}".strip()]
    return ", ".join(part for part in parts if part)


def search(query: str, key: str) -> dict:
    resp = requests.post(
        URL, json={"textQuery": query, "pageSize": 1},
        headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELDS},
        timeout=config.TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    return resp.json()


def lookup(row: dict, key: str, cache_dir: Path, refresh: bool = False, search_fn=None) -> dict:
    """The Places response for one restaurant, from the cache when we already have it."""
    cache = cache_dir / f"{row['camis']}.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text())
    data = (search_fn or search)(build_query(row), key)
    cache.write_text(json.dumps(data, indent=2))
    time.sleep(SECONDS_BETWEEN_CALLS)
    return data


# ---------- what came back ----------

def website_type(url: str) -> str:
    """none, social_or_listing, ordering_or_booking, or own_site."""
    host = host_of(url)
    if not host:
        return "none"
    if any(host == d or host.endswith("." + d) for d in LISTING_OR_SOCIAL):
        return "social_or_listing"
    if any(host == d or host.endswith("." + d) for d in ORDERING_OR_BOOKING):
        return "ordering_or_booking"
    return "own_site"


def make_result(row: dict, data: dict) -> dict:
    """One line of the review sheet, from our restaurant and the top place Google returned."""
    places = data.get("places", [])
    top = places[0] if places else {}
    found_url = top.get("websiteUri", "")
    return {
        "camis": row["camis"],
        "name": row.get("name", ""),
        "address": f"{row.get('building', '')} {row.get('street', '')}".strip(),
        "query": build_query(row),
        "found_name": top.get("displayName", {}).get("text", ""),
        "found_address": top.get("formattedAddress", ""),
        "found_url": found_url,
        "website_type": website_type(found_url) if top else "no_result",
        "review": "",
        "notes": "",
    }


def error_result(row: dict, message: str) -> dict:
    result = {column: "" for column in RESULT_COLUMNS}
    result.update({
        "camis": row["camis"], "name": row.get("name", ""), "query": build_query(row),
        "website_type": "api_error", "notes": message[:200],
    })
    return result


def run_lookup(rows: list, key: str, cache_dir: Path, refresh: bool = False, search_fn=None) -> list:
    results = []
    for row in rows:
        try:
            data = lookup(row, key, cache_dir, refresh, search_fn)
        except requests.RequestException as error:
            results.append(error_result(row, str(error)))
            continue
        results.append(make_result(row, data))
    return results


# ---------- reporting ----------

def write_csv(path: Path, rows: list, columns: list) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def has_reviews(path: Path) -> bool:
    """True when the review sheet already has anything typed in the review or notes columns."""
    if not path.exists():
        return False
    with open(path, newline="", encoding="utf-8") as f:
        return any((r.get("review") or "").strip() or (r.get("notes") or "").strip()
                   for r in csv.DictReader(f))


def summarize(results: list) -> str:
    total = len(results)
    types = Counter(r["website_type"] for r in results)
    order = ["own_site", "ordering_or_booking", "social_or_listing", "none", "no_result", "api_error"]
    lines = [f"Restaurants looked up: {total}"]
    for t in order:
        if types[t]:
            lines.append(f"  {t}: {types[t]} ({types[t] / total:.0%})")
    return "\n".join(lines)


def score(review_path: Path) -> str:
    """Count the hand-filled `review` column (correct / wrong / unsure)."""
    with open(review_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    counts = Counter((r["review"] or "").strip().lower() for r in rows)
    reviewed = counts["correct"] + counts["wrong"] + counts["unsure"]
    if not reviewed:
        return "No rows reviewed yet. Fill the review column with correct, wrong or unsure."
    decided = counts["correct"] + counts["wrong"]
    share = f"{counts['correct'] / decided:.0%}" if decided else "n/a"
    return (f"Reviewed {reviewed} of {len(rows)} restaurants\n"
            f"  correct {counts['correct']}, wrong {counts['wrong']}, unsure {counts['unsure']}\n"
            f"  correct among decided: {share}")


# ---------- command line ----------

def shown(path: Path) -> str:
    """A path as shown to the user: relative to the project folder when it is inside it."""
    try:
        return str(path.relative_to(config.PROJECT_ROOT))
    except ValueError:
        return str(path)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--n", type=int, default=100, help="sample size (default 100)")
    p.add_argument("--seed", type=int, default=42, help="random seed (default 42)")
    p.add_argument("--exclude", type=Path, help="an earlier sample.csv: draw only restaurants that are not in it")
    p.add_argument("--cleaned", type=Path, help="cleaned table (default: newest in data/cleaned)")
    p.add_argument("--lookup", action="store_true", help="call the Places API (billed). Without it, only draw the sample")
    p.add_argument("--limit", type=int, help="with --lookup, only look up this many restaurants")
    p.add_argument("--refresh", action="store_true", help="ignore the cache and look everything up again")
    p.add_argument("--score", action="store_true", help="count the hand-filled review column")
    args = p.parse_args()

    out_dir = OUT_ROOT / f"seed{args.seed}_n{args.n}"
    review_path = out_dir / "review.csv"

    if args.score:
        if not review_path.exists():
            raise SystemExit(f"{review_path} not found. Run with --lookup first.")
        print(score(review_path))
        return

    cleaned = args.cleaned or find_cleaned_table()
    study = load_study_restaurants(cleaned)
    if args.exclude:
        before = len(study)
        study = exclude_already_drawn(study, args.exclude)
        print(f"Left out {before - len(study)} restaurants already in {shown(args.exclude)}")
    sample = draw_sample(study, args.n, args.seed)

    (out_dir / "cache").mkdir(parents=True, exist_ok=True)
    write_csv(out_dir / "sample.csv", [{c: r.get(c, "") for c in SAMPLE_COLUMNS} for r in sample], SAMPLE_COLUMNS)
    print(f"Drew {len(sample)} of {len(study)} in-study restaurants (seed {args.seed}) from {cleaned.name}")
    print(f"Saved: {shown(out_dir / 'sample.csv')}")

    if not args.lookup:
        print(f"\nNo API calls made. Add --lookup to look up {len(sample)} restaurants (try --lookup --limit 3 first).")
        return

    if has_reviews(review_path):
        raise SystemExit(f"{shown(review_path)} already has your reviews in it and --lookup would erase them.\n"
                         "Nothing was looked up. To start over, rename or delete that file first.")

    rows = sample[: args.limit] if args.limit else sample
    results = run_lookup(rows, load_key(), out_dir / "cache", args.refresh)
    write_csv(review_path, results, RESULT_COLUMNS)

    for r in results:
        print(f"{r['website_type']:<20} {r['name'][:28]:<28} -> {r['found_name'][:28]:<28} {r['found_url']}")
    print("\n" + summarize(results))
    print(f"\nSaved: {shown(review_path)}")
    print("Open it, check each website, and fill the review column with correct, wrong or unsure.")


if __name__ == "__main__":
    main()
