"""Print results by borough, chain and cuisine as markdown tables.

Reads files the pipeline already writes, and changes nothing:
  results.csv     from join_results.py or merge_runs.py (the score for every restaurant)
  review.csv      from places_sample_pilot.py --lookup (what Google Places returned)
  cleaned table   from cli.py clean (borough, cuisine and brand of every restaurant)

Run it from the project folder:
  python src/breakdowns.py                                  # the merged folder
  python src/breakdowns.py --dir data/processed/places_random_pilot/seed8_n6000
  python src/breakdowns.py --out data/processed/places_random_pilot/merged/breakdowns.md

Columns:
  Own site found   Google Places returned the restaurant's own website
  Has a score      the Allergen Information Score is 0 to 4, not N/A
  Tier 4 (all)     score 4, as a share of every restaurant in the group
  Tier 4 (scored)  score 4, as a share of the restaurants that have a score

A chain is a brand (brand_key) with at least --chain-min restaurants in the whole study population, not
only in the sample, so the definition does not change with the sample size.
"""
import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

import config
from places_sample_pilot import OUT_ROOT, find_cleaned_table, load_study_restaurants, shown

DEFAULT_DIR = OUT_ROOT / "merged"
HEADER = "| {} | Restaurants | Own site found | Has a score | Tier 4 (all) | Tier 4 (scored) |"
BOROUGH_ORDER = ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"]


def read_rows(path: Path) -> list:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def has_score(row: dict) -> bool:
    return (row.get("allergen_information_score") or "").strip() not in ("", "N/A")


def brand_sizes(study: list) -> Counter:
    """How many restaurants each brand has in the whole study population."""
    return Counter(row["brand_key"] for row in study if row.get("brand_key"))


def summarize(rows: list) -> dict:
    """Counts for one group. Each row needs 'allergen_information_score' and 'website_type'."""
    scored = [r for r in rows if has_score(r)]
    top = sum(1 for r in scored if r["allergen_information_score"].strip() == "4")
    return {
        "n": len(rows),
        "own": sum(1 for r in rows if r.get("website_type") == "own_site"),
        "scored": len(scored),
        "top": top,
    }


def share(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "n/a"


def line(label: str, counts: dict) -> str:
    n, scored = counts["n"], counts["scored"]
    return (f"| {label} | {n:,} | {share(counts['own'], n)} | {share(scored, n)} | "
            f"{share(counts['top'], n)} | {share(counts['top'], scored)} |")


def attach(results: list, review: list, cleaned: list, sizes: Counter, chain_min: int) -> list:
    """One row per sampled restaurant with its score, website type, borough, cuisine and chain flag."""
    site_type = {r["camis"]: r.get("website_type", "") for r in review}
    info = {r["camis"]: r for r in cleaned}
    rows = []
    for r in results:
        base = info.get(r["camis"])
        if base is None:
            continue
        rows.append({
            "allergen_information_score": r.get("allergen_information_score", ""),
            "website_type": site_type.get(r["camis"], ""),
            "borough": (base.get("borough") or "").strip() or "Unknown",
            "cuisine": (base.get("cuisine") or "").strip() or "Unknown",
            "chain": sizes[base.get("brand_key", "")] >= chain_min,
        })
    return rows


def group_table(title: str, rows: list, key, order=None, min_n: int = 0) -> list:
    groups = defaultdict(list)
    for r in rows:
        groups[key(r)].append(r)
    names = sorted(groups, key=lambda k: -len(groups[k]))
    if order:
        names = [k for k in order if k in groups] + [k for k in names if k not in order]
    out = [HEADER.format(title), "|---|---|---|---|---|---|"]
    for name in names:
        if len(groups[name]) >= min_n:
            out.append(line(name, summarize(groups[name])))
    return out


def build_report(rows: list, chain_min: int, min_cuisine: int) -> str:
    parts = [f"Restaurants: {len(rows):,}", "", "### By borough", ""]
    parts += group_table("Borough", rows, lambda r: r["borough"], order=BOROUGH_ORDER)
    parts += ["", f"### Chain or not (chain = brand with {chain_min} or more restaurants in the study population)", ""]
    parts += group_table("Group", rows, lambda r: "Chain" if r["chain"] else "Not a chain")
    parts += ["", f"### By cuisine (cuisines with at least {min_cuisine} restaurants in the sample)", ""]
    parts += group_table("Cuisine", rows, lambda r: r["cuisine"], min_n=min_cuisine)
    parts += ["", "Counts only. No significance tests or confidence intervals.", ""]
    return "\n".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Results by borough, chain and cuisine, as markdown tables.")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR,
                        help="folder with results.csv and review.csv (default: the merged folder)")
    parser.add_argument("--restaurants", type=Path, help="cleaned table (default: newest in data/cleaned)")
    parser.add_argument("--chain-min", type=int, default=5, help="restaurants a brand needs to count as a chain (default 5)")
    parser.add_argument("--min-cuisine", type=int, default=150, help="smallest cuisine group to show (default 150)")
    parser.add_argument("--out", type=Path, help="also write the markdown to this file")
    args = parser.parse_args()

    results_path, review_path = args.dir / "results.csv", args.dir / "review.csv"
    for path in (results_path, review_path):
        if not path.exists():
            raise SystemExit(f"Missing {shown(path)}. Run src/join_results.py (and merge_runs.py) first.")
    cleaned_path = args.restaurants or find_cleaned_table()

    study = load_study_restaurants(cleaned_path)
    rows = attach(read_rows(results_path), read_rows(review_path), read_rows(cleaned_path),
                  brand_sizes(study), args.chain_min)
    text = build_report(rows, args.chain_min, args.min_cuisine)
    print(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"\nWrote {shown(args.out)}")


if __name__ == "__main__":
    main()
