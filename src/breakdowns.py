"""Print the score tiers by borough, chain and cuisine as markdown tables.

Reads files the pipeline already writes, and changes nothing:
  results.csv     from join_results.py or merge_runs.py (the score for every restaurant)
  cleaned table   from cli.py clean (borough, cuisine and brand of every restaurant)

Run it from the project folder:
  python src/breakdowns.py                                  # the merged folder
  python src/breakdowns.py --dir data/processed/places_random_pilot/seed8_n6000
  python src/breakdowns.py --out data/processed/places_random_pilot/merged/breakdowns.md

Each row is one group. The tier columns are shares of ALL restaurants in the group, Unknown included, so a
row adds up to 100%. Unknown means no score: no website, a blocked or failed crawl, or nothing readable.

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
TIERS = ["4", "3", "2", "1", "0"]
HEADER = "| {} | Restaurants | Unknown | Tier 4 | Tier 3 | Tier 2 | Tier 1 | Tier 0 |"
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
    """Counts for one group: restaurants, Unknown, and how many are at each tier."""
    counts = {"n": len(rows), "unknown": 0, **{t: 0 for t in TIERS}}
    for r in rows:
        if has_score(r):
            counts[r["allergen_information_score"].strip()] += 1
        else:
            counts["unknown"] += 1
    return counts


def share(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "n/a"


def line(label: str, counts: dict) -> str:
    n = counts["n"]
    cells = [share(counts["unknown"], n)] + [share(counts[t], n) for t in TIERS]
    return f"| {label} | {n:,} | " + " | ".join(cells) + " |"


def attach(results: list, cleaned: list, sizes: Counter, chain_min: int) -> list:
    """One row per sampled restaurant with its score, borough, cuisine and chain flag."""
    info = {r["camis"]: r for r in cleaned}
    rows = []
    for r in results:
        base = info.get(r["camis"])
        if base is None:
            continue
        rows.append({
            "allergen_information_score": r.get("allergen_information_score", ""),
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
    out = [HEADER.format(title), "|---|---|---|---|---|---|---|---|"]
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
    parts += ["", "Shares are of all restaurants in the group, so each row adds up to 100% (rounding aside).",
              "Counts only. No significance tests or confidence intervals.", ""]
    return "\n".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Score tiers by borough, chain and cuisine, as markdown tables.")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR,
                        help="folder with results.csv (default: the merged folder)")
    parser.add_argument("--restaurants", type=Path, help="cleaned table (default: newest in data/cleaned)")
    parser.add_argument("--chain-min", type=int, default=5, help="restaurants a brand needs to count as a chain (default 5)")
    parser.add_argument("--min-cuisine", type=int, default=150, help="smallest cuisine group to show (default 150)")
    parser.add_argument("--out", type=Path, help="also write the markdown to this file")
    args = parser.parse_args()

    results_path = args.dir / "results.csv"
    if not results_path.exists():
        raise SystemExit(f"Missing {shown(results_path)}. Run src/join_results.py (and merge_runs.py) first.")
    cleaned_path = args.restaurants or find_cleaned_table()

    study = load_study_restaurants(cleaned_path)
    rows = attach(read_rows(results_path), read_rows(cleaned_path), brand_sizes(study), args.chain_min)
    text = build_report(rows, args.chain_min, args.min_cuisine)
    print(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"\nWrote {shown(args.out)}")


if __name__ == "__main__":
    main()
