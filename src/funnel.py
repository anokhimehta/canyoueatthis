"""Print the funnel for a random-sample run as markdown tables.

Reads two files the pipeline already writes, and changes nothing:
  review.csv    from places_sample_pilot.py --lookup (what Google Places returned)
  results.csv   from join_results.py (crawl and extraction result for every restaurant)

Run it from the project folder. Right after the lookup it shows the Places step only; after the join step it shows everything:
  python src/funnel.py --n 1000 --seed 7
  python src/funnel.py --n 1000 --seed 7 --out data/processed/places_random_pilot/seed7_n1000/funnel.md

Counts are shown per crawl group (one crawl per brand and website) and per restaurant. A group's result
is copied onto every restaurant in it, so the two columns differ only when chains share a website.
"""
import argparse
import csv
from collections import Counter
from pathlib import Path
import config

from places_sample_pilot import OUT_ROOT, shown

SIGNALS = list(config.SIGNAL_PATTERNS)
EXPLICIT = ["allergen_disclosure", "allergen_labels"]
PLACES_ORDER = ["own_site", "ordering_or_booking", "social_or_listing", "none", "no_result", "api_error"]


def read_rows(path: Path) -> list:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _num(value) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _has(row: dict, names: list) -> bool:
    return any(_num(row.get(name)) > 0 for name in names)


def build_funnel(review_rows: list, result_rows: list) -> dict:
    """Counts at each step, as {'groups': n, 'restaurants': n} where a step has both."""
    with_result = [
        r for r in result_rows
        if r.get("result_from") in ("self", "group")
        and r.get("crawl_outcome") not in ("", None, "not_crawled")
    ]
    groups = [r for r in with_result if r["result_from"] == "self"]

    def both(pred) -> dict:
        return {"groups": sum(1 for r in groups if pred(r)), "restaurants": sum(1 for r in with_result if pred(r))}

    completed = lambda r: r.get("extraction_status") == "completed"
    return {
        "sample": len(review_rows) or len(result_rows),
        "places": Counter(r.get("website_type", "") for r in review_rows),
        "status": Counter(r.get("status", "") for r in result_rows),
        "crawled": both(lambda r: True),
        "shared_restaurants": sum(1 for r in with_result if _num(r.get("group_size")) > 1),
        "homepage": both(lambda r: r.get("crawl_outcome") == "ok"),
        "crawl_outcomes": Counter(r.get("crawl_outcome", "") for r in groups),
        "menu": both(lambda r: r.get("menu_discovery_status") == "menu_candidates_retrieved"),
        "menu_status": Counter(r.get("menu_discovery_status", "") for r in groups if r.get("crawl_outcome") == "ok"),
        "completed": both(completed),
        "explicit": both(lambda r: completed(r) and _has(r, EXPLICIT)),
        "signals": {s: both(lambda r, s=s: completed(r) and _has(r, [s])) for s in SIGNALS},
        "no_signal": both(lambda r: completed(r) and not _has(r, SIGNALS)),
        "detector_versions": Counter(r.get("detector_version", "") for r in with_result if completed(r)),
        "score_distribution": Counter(str(r.get("allergen_information_score", "")).strip() or "N/A" for r in result_rows),
    }


def _pct(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "n/a"


def format_markdown(f: dict, places_only: bool = False) -> str:
    sample = f["sample"]
    lines = [f"Restaurants in the sample: {sample}", "", "### Step 1: what Google Places returned", "",
             "| Result | Restaurants | Share |", "|---|---|---|"]
    for kind in PLACES_ORDER + sorted(set(f["places"]) - set(PLACES_ORDER) - {""}):
        if f["places"].get(kind):
            lines.append(f"| {kind} | {f['places'][kind]} | {_pct(f['places'][kind], sample)} |")
    if places_only:
        return "\n".join(lines)

    lines += ["", "### Step 2: crawl and extract", "",
              "| Step | Crawl groups | Restaurants | Share of restaurants crawled |", "|---|---|---|---|"]
    total = f["crawled"]["restaurants"]
    for label, key in [("Crawled (own site)", "crawled"), ("Homepage retrieved", "homepage"),
                       ("Menu pages found", "menu"), ("Extraction completed", "completed"),
                       ("Explicit disclosure or allergen labels", "explicit")]:
        v = f[key]
        lines.append(f"| {label} | {v['groups']} | {v['restaurants']} | {_pct(v['restaurants'], total)} |")
    lines.append(f"\nRestaurants that share a crawl with another restaurant: {f['shared_restaurants']}")
    lines.append(
    "Explicit disclosure or allergen labels = at least one "
    "match in allergen_disclosure or allergen_labels."
)

    done = f["completed"]
    lines += ["", "### Step 3: signals among completed extractions", "",
              "| Signal | Crawl groups | Restaurants | Share of restaurants |", "|---|---|---|---|"]
    for s in SIGNALS:
        v = f["signals"][s]
        lines.append(f"| {s} | {v['groups']} | {v['restaurants']} | {_pct(v['restaurants'], done['restaurants'])} |")
    v = f["no_signal"]
    lines.append(f"| nothing at all | {v['groups']} | {v['restaurants']} | {_pct(v['restaurants'], done['restaurants'])} |")

    lines += [
        "",
        "### Step 4: Allergen Information Score",
        "",
        "| Score | Restaurants | Share of sample |",
        "|---|---|---|",
    ]

    for score in ("0", "1", "2", "3", "4", "N/A"):
        count = f["score_distribution"].get(score, 0)
        lines.append(
            f"| {score} | {count} | {_pct(count, sample)} |"
        )
    lines += ["", "### Where restaurants dropped out", "", "Not crawled, by reason (restaurants):", ""]
    for reason, count in f["status"].most_common():
        if reason and reason != "eligible":
            lines.append(f"- {reason}: {count}")
    lines += ["", "Crawl outcome (crawl groups):", ""]
    for reason, count in f["crawl_outcomes"].most_common():
        if reason:
            lines.append(f"- {reason}: {count}")
    lines += ["", "Menu discovery for retrieved homepages (crawl groups):", ""]
    for reason, count in f["menu_status"].most_common():
        if reason:
            lines.append(f"- {reason}: {count}")
    versions = ", ".join(f"{v or 'unknown'} ({n})" for v, n in f["detector_versions"].items()) or "none"
    lines += ["", f"Detector versions used: {versions}"]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--n", type=int, default=100, help="sample size the run was made with (default 100)")
    p.add_argument("--seed", type=int, default=42, help="seed the run was made with (default 42)")
    p.add_argument("--dir", type=Path, help="folder with review.csv and results.csv (default: the pilot folder)")
    p.add_argument("--out", type=Path, help="also write the markdown to this file")
    args = p.parse_args()

    folder = args.dir or OUT_ROOT / f"seed{args.seed}_n{args.n}"
    review, results = folder / "review.csv", folder / "results.csv"
    if not review.exists():
        raise SystemExit(f"{shown(review)} not found. Run places_sample_pilot.py --lookup first.")
    places_only = not results.exists()
    if places_only:
        print(f"({shown(results)} not found, so only the Places step is shown. Run join_results.py for the rest.)\n")

    text = format_markdown(build_funnel(read_rows(review), [] if places_only else read_rows(results)), places_only)
    print(text)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
        print(f"\nSaved: {shown(args.out)}")


if __name__ == "__main__":
    main()
