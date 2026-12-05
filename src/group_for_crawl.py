"""Turn the Places pilot's review sheet into a crawl table with one row per website group.

Restaurants with the same brand_key (the name, tidied) AND the same website are one group. "Same
website" means the same main domain, so dunkindonuts.com and locations.dunkindonuts.com match.
Each group is crawled once, through its representative (the lowest camis). A later step copies
that one result back onto every restaurant in the group.

Nothing here calls Google or crawls anything. Run it after filling in the review column:
  python src/group_for_crawl.py
  python src/group_for_crawl.py --include-unreviewed   # also use own sites you have not reviewed yet
  python src/group_for_crawl.py --review path/to/review.csv

Reads review.csv from data/processed/places_random_pilot/seed<S>_n<N>/ and writes next to it:
  crawl_table.csv   camis,name,url, one row per group. Feed it to: python src/cli.py crawl --table ...
  groups.csv        every restaurant in the sheet: its status, brand_key, site, and which restaurant
                    stands in for it in the crawl (rep_camis) and how big its group is

A restaurant is crawled only if its website is its own site (not social, listing, or ordering)
and a person marked it correct. Everything else stays in groups.csv with the reason.
"""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

from clean import brand_key
from places_pilot import host_of
from places_sample_pilot import OUT_ROOT, shown

CRAWL_COLUMNS = ["camis", "name", "url"]
GROUP_COLUMNS = ["camis", "name", "brand_key", "site", "status", "rep_camis", "group_size"]

# Sites where many unrelated businesses each get a subdomain (name.square.site). For these the full
# host is the site, because the main domain says nothing about which business it is.
SHARED_HOSTING = {
    "square.site", "wixsite.com", "wix.com", "squarespace.com", "godaddysites.com", "weebly.com",
    "webflow.io", "myshopify.com", "business.site", "blogspot.com", "wordpress.com", "netlify.app",
    "vercel.app", "github.io", "carrd.co", "toasttab.com", "order.online", "wpengine.com",
}
SECOND_LEVELS = {"co", "com", "org", "net", "gov", "edu", "ac"}   # co.uk, com.au and so on

ELIGIBLE = "eligible"
NOT_CRAWLABLE = {
    "none": "no_website",
    "no_result": "no_website",
    "api_error": "api_error",
    "social_or_listing": "not_own_site",
    "ordering_or_booking": "not_own_site",
}


def camis_order(camis: str):
    """Sort numerically when the id is a number, so the lowest id is the same every time."""
    return (0, int(camis), camis) if camis.isdigit() else (1, 0, camis)


def site_of(url: str) -> str:
    """The website a url belongs to, for grouping: its main domain.

    'https://locations.dunkindonuts.com/x' -> 'dunkindonuts.com'. Shared site builders keep their
    full host ('sobaya.square.site'). Empty string when the url has no readable host.
    """
    host = host_of(url)
    labels = host.split(".")
    if len(labels) <= 2 or all(label.isdigit() for label in labels):
        return host
    keep = 3 if len(labels[-1]) == 2 and labels[-2] in SECOND_LEVELS else 2
    main = ".".join(labels[-keep:])
    return host if main in SHARED_HOSTING else main


def status_of(row: dict, include_unreviewed: bool) -> str:
    """'eligible' when the row should be crawled, otherwise the reason it should not."""
    kind = (row.get("website_type") or "").strip()
    if kind in NOT_CRAWLABLE:
        return NOT_CRAWLABLE[kind]
    if not (row.get("found_url") or "").strip():
        return "no_website"
    review = (row.get("review") or "").strip().lower()
    if review == "correct":
        return ELIGIBLE
    if review == "":
        return ELIGIBLE if include_unreviewed else "not_reviewed"
    if review == "wrong":
        return "review_wrong"
    if review == "unsure":
        return "review_unsure"
    return "review_unrecognized"      # a typo in the review column: do not guess


def group_rows(rows: list, include_unreviewed: bool = False) -> tuple:
    """Returns (crawl rows, group rows). One crawl row per (brand_key, site) group."""
    members = []
    groups = defaultdict(list)
    for row in rows:
        status = status_of(row, include_unreviewed)
        site = site_of(row.get("found_url", "")) if status == ELIGIBLE else ""
        entry = {
            "camis": row["camis"], "name": row.get("name", ""), "brand_key": brand_key(row.get("name", "")),
            "site": site, "status": status, "rep_camis": "", "group_size": "",
            "url": (row.get("found_url") or "").strip(),
        }
        members.append(entry)
        if status == ELIGIBLE and site:
            groups[(entry["brand_key"], site)].append(entry)
        elif status == ELIGIBLE:
            entry["status"] = "no_website"          # a url we cannot read a site from

    crawl = []
    for key in sorted(groups, key=lambda k: min(camis_order(m["camis"]) for m in groups[k])):
        group = sorted(groups[key], key=lambda m: camis_order(m["camis"]))
        rep = group[0]
        crawl.append({"camis": rep["camis"], "name": rep["name"], "url": rep["url"]})
        for member in group:
            member["rep_camis"] = rep["camis"]
            member["group_size"] = len(group)
    return crawl, members


def write_csv(path: Path, rows: list, columns: list) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def describe(crawl: list, members: list) -> str:
    eligible = [m for m in members if m["status"] == ELIGIBLE]
    shared = [m for m in eligible if m["group_size"] > 1]
    reasons = defaultdict(int)
    for m in members:
        if m["status"] != ELIGIBLE:
            reasons[m["status"]] += 1
    lines = [
        f"Restaurants in the sheet: {len(members)}",
        f"  Can be crawled: {len(eligible)}",
        f"  Crawl jobs (one per group): {len(crawl)}",
        f"  Restaurants that share a crawl with another: {len(shared)}",
    ]
    for reason, count in sorted(reasons.items(), key=lambda item: -item[1]):
        lines.append(f"  Not crawled, {reason}: {count}")
    big = defaultdict(list)
    for m in shared:
        big[m["rep_camis"]].append(m)
    for rep, group in sorted(big.items(), key=lambda item: -len(item[1])):
        lines.append(f"  Group of {len(group)}: {group[0]['name']} ({group[0]['site']})")
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--n", type=int, default=100, help="sample size the sheet was made with (default 100)")
    p.add_argument("--seed", type=int, default=42, help="seed the sheet was made with (default 42)")
    p.add_argument("--review", type=Path, help="review.csv to read (default: the pilot folder for --seed and --n)")
    p.add_argument("--include-unreviewed", action="store_true",
                   help="also crawl own sites whose review cell is still empty")
    args = p.parse_args()

    review_path = args.review or OUT_ROOT / f"seed{args.seed}_n{args.n}" / "review.csv"
    if not review_path.exists():
        raise SystemExit(f"{review_path} not found. Run places_sample_pilot.py --lookup first.")
    with open(review_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    crawl, members = group_rows(rows, args.include_unreviewed)
    out_dir = review_path.parent
    write_csv(out_dir / "crawl_table.csv", crawl, CRAWL_COLUMNS)
    write_csv(out_dir / "groups.csv", members, GROUP_COLUMNS)

    print(describe(crawl, members))
    print(f"\nSaved: {shown(out_dir / 'crawl_table.csv')}")
    print(f"Saved: {shown(out_dir / 'groups.csv')}")


if __name__ == "__main__":
    main()
