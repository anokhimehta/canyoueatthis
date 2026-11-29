"""Pilot: does Google Places return the right website for restaurants we know?

For each restaurant in a CSV (camis,name,url) this sends one Text Search for
"<name>, New York, NY" and compares the website Places returns with the url
in the CSV. Nothing is crawled.

Responses are cached in data/processed/places_pilot/, so rerunning does not
call (or bill) the API again for restaurants already looked up.

Run from the project folder:
  python src/places_pilot.py
  python src/places_pilot.py --table data/test_restaurants.csv --limit 3
  python src/places_pilot.py --refresh      # ignore the cache
"""
import argparse
import csv
import json
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

import config
from places_smoke import FIELDS, URL, load_key

OUT_DIR = config.PROJECT_ROOT / "data" / "processed" / "places_pilot"
RESULTS_CSV = OUT_DIR / "results.csv"
DEFAULT_TABLE = config.PROJECT_ROOT / "data" / "test_restaurants.csv"
SECONDS_BETWEEN_CALLS = 0.2


def host_of(url: str) -> str:
    """'https://www.Example.com/menu' -> 'example.com'. Empty string if no url."""
    if not url:
        return ""
    if "//" not in url:
        url = "//" + url
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def same_site(expected: str, found: str) -> bool:
    """True when both urls point at the same website host."""
    a, b = host_of(expected), host_of(found)
    return bool(a) and a == b


def search(query: str, key: str) -> dict:
    resp = requests.post(
        URL,
        json={"textQuery": query, "pageSize": 3},
        headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELDS},
        timeout=config.TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    return resp.json()


def lookup(row: dict, key: str, refresh: bool) -> dict:
    """Return the Places response for one restaurant, using the cache."""
    cache = OUT_DIR / f"{row['camis']}.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text())
    data = search(f"{row['name']}, New York, NY", key)
    cache.write_text(json.dumps(data, indent=2))
    time.sleep(SECONDS_BETWEEN_CALLS)
    return data


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--table", type=Path, default=DEFAULT_TABLE)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--refresh", action="store_true")
    args = p.parse_args()

    with open(args.table, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if args.limit:
        rows = rows[: args.limit]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    key = load_key()
    results = []

    for row in rows:
        data = lookup(row, key, args.refresh)
        places = data.get("places", [])
        top = places[0] if places else {}
        found = top.get("websiteUri", "")
        # Did any of the (up to 3) results have the right site?
        any_match = any(same_site(row["url"], pl.get("websiteUri", "")) for pl in places)
        if not places:
            status = "no_result"
        elif same_site(row["url"], found):
            status = "match"
        elif any_match:
            status = "match_not_first"
        elif not found:
            status = "no_website"
        else:
            status = "mismatch"
        results.append({
            "camis": row["camis"],
            "name": row["name"],
            "expected_url": row["url"],
            "matched_name": top.get("displayName", {}).get("text", ""),
            "matched_address": top.get("formattedAddress", ""),
            "found_url": found,
            "place_id": top.get("id", ""),
            "status": status,
        })

    with open(RESULTS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)

    for r in results:
        print(f"{r['status']:<16} {r['name'][:28]:<28} -> {r['matched_name'][:28]:<28} {r['found_url']}")
    n_match = sum(r["status"] in ("match", "match_not_first") for r in results)
    n_first = sum(r["status"] == "match" for r in results)
    print(f"\n{n_first}/{len(results)} correct as first result, {n_match}/{len(results)} within top 3")
    print("Saved:", RESULTS_CSV.relative_to(config.PROJECT_ROOT))


if __name__ == "__main__":
    main()
