"""A small hand-picked test set for chains. Not a random sample and not for accuracy numbers.

It exists to try the brand grouping on real restaurants, because a random 100 has almost no repeats.
It picks 25 in-study restaurants: chains that should group, spelling variants of one brand, unrelated
restaurants that share a name, and a few independents. The same picks come out every time.

Like the random pilot, it makes NO API calls unless you add --lookup. It reuses that script's lookup
code and never changes it. Results go in their own folder, so nothing in the random pilot is touched.

Run from the project folder (after: python src/cli.py clean):
  python src/chain_test_pilot.py                 # pick the 25, no API calls
  python src/chain_test_pilot.py --lookup        # look them up in Google Places (billed)
Then fill in the review column of review.csv and run:
  python src/group_for_crawl.py --review data/processed/chain_test/review.csv

Output goes in data/processed/chain_test/ (not committed):
  sample.csv   the restaurants picked, with why each one is there
  review.csv   what Places returned, plus an empty `review` column to fill in
  cache/       one saved Places response per restaurant
"""
import argparse
import random
from pathlib import Path

import config
from places_sample_pilot import (RESULT_COLUMNS, SAMPLE_COLUMNS, find_cleaned_table, has_reviews,
                                 load_study_restaurants, run_lookup, shown, summarize, write_csv)
from places_smoke import load_key

OUT_DIR = config.PROJECT_ROOT / "data" / "processed" / "chain_test"
SEED = 42
INDEPENDENTS = 6

# (brand_key, how many to pick, why it is in the test)
BRANDS = [
    ("dunkin", 3, "chain"),
    ("dominos", 3, "chain"),
    ("starbucks", 2, "chain"),
    ("prince street pizza", 2, "small_brand"),
    ("lindustrie pizzeria", 3, "small_brand"),
    ("dunkin donuts", 1, "spelling_variant"),
    ("dunkin baskin robbins", 1, "spelling_variant"),
    ("china house", 2, "same_name_different_business"),
    ("golden dragon", 2, "same_name_different_business"),
]
SAMPLE_OUT_COLUMNS = SAMPLE_COLUMNS + ["brand_key", "test_role"]


def pick(rows: list, seed: int = SEED, independents: int = INDEPENDENTS) -> tuple:
    """Returns (picked rows, notes). Same rows and seed always give the same picks."""
    by_brand = {}
    for row in sorted(rows, key=lambda r: r["camis"]):
        by_brand.setdefault(row["brand_key"], []).append(row)

    picked, notes, named = [], [], {key for key, _, _ in BRANDS}
    for key, count, role in BRANDS:
        pool = by_brand.get(key, [])
        chosen = random.Random(f"{seed}:{key}").sample(pool, min(count, len(pool)))
        if len(chosen) < count:
            notes.append(f"Only {len(chosen)} of {count} wanted for '{key}' are in the study.")
        picked += [dict(r, test_role=role) for r in chosen]

    singles = sorted((k for k, v in by_brand.items() if len(v) == 1 and k and k not in named))
    for key in random.Random(f"{seed}:independents").sample(singles, min(independents, len(singles))):
        picked.append(dict(by_brand[key][0], test_role="independent"))
    return sorted(picked, key=lambda r: r["camis"]), notes


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cleaned", type=Path, help="cleaned table (default: newest in data/cleaned)")
    p.add_argument("--lookup", action="store_true", help="call the Places API (billed). Without it, only pick the restaurants")
    p.add_argument("--refresh", action="store_true", help="ignore the cache and look everything up again")
    args = p.parse_args()

    cleaned = args.cleaned or find_cleaned_table()
    study = load_study_restaurants(cleaned)
    if study and "brand_key" not in study[0]:
        raise SystemExit(f"{cleaned} has no brand_key column. Re-run: python src/cli.py clean")
    picked, notes = pick(study)

    (OUT_DIR / "cache").mkdir(parents=True, exist_ok=True)
    write_csv(OUT_DIR / "sample.csv", [{c: r.get(c, "") for c in SAMPLE_OUT_COLUMNS} for r in picked], SAMPLE_OUT_COLUMNS)
    print(f"Picked {len(picked)} restaurants for the chain test from {cleaned.name}")
    for note in notes:
        print(f"  Note: {note}")
    print(f"Saved: {shown(OUT_DIR / 'sample.csv')}")

    if not args.lookup:
        print(f"\nNo API calls made. Add --lookup to look up {len(picked)} restaurants.")
        return

    review_path = OUT_DIR / "review.csv"
    if has_reviews(review_path):
        raise SystemExit(f"{shown(review_path)} already has your reviews in it and --lookup would erase them.\n"
                         "Nothing was looked up. To start over, rename or delete that file first.")

    results = run_lookup(picked, load_key(), OUT_DIR / "cache", args.refresh)
    write_csv(review_path, results, RESULT_COLUMNS)
    for r in results:
        print(f"{r['website_type']:<20} {r['name'][:28]:<28} -> {r['found_name'][:28]:<28} {r['found_url']}")
    print("\n" + summarize(results))
    print(f"\nSaved: {shown(review_path)}")
    print("Open it, check each website, fill the review column, then run:")
    print(f"  python src/group_for_crawl.py --review {shown(review_path)}")


if __name__ == "__main__":
    main()
