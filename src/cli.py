
"""Command-line entry point for the crawl and extract steps.

Examples (run from the project folder):
  python src/cli.py crawl --camis test_smor --name "Smor" --url https://www.smornyc.com/
  python src/cli.py crawl --table data/test_restaurants.csv
  python src/cli.py crawl --table data/test_restaurants.csv --camis test_smor
  python src/cli.py crawl --table data/test_restaurants.csv --limit 1
  python src/cli.py extract --camis test_smor test_missada
  python src/cli.py extract --table data/test_restaurants.csv
  python src/cli.py clean
"""

import argparse
import csv
import sys
from functools import partial
from pathlib import Path

import config
from crawl import crawl_batch
from extract import analyze_restaurant
from render import RenderedFetcher, crawl_site_auto, render_summary


def load_table(path: Path) -> list:
    """Read a CSV with columns camis, name, url (column names are not case-sensitive)."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        if reader.fieldnames is None:
            raise ValueError(f"{path} is empty")

        columns = {name.strip().lower(): name for name in reader.fieldnames}
        missing = {"camis", "name", "url"} - set(columns)

        if missing:
            raise ValueError(
                f"{path} is missing column(s): {', '.join(sorted(missing))}"
            )

        return [
            {
                "camis": row[columns["camis"]].strip(),
                "name": row[columns["name"]].strip(),
                "url": (row[columns["url"]] or "").strip(),
            }
            for row in reader
        ]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Crawl restaurant websites and look for allergen information."
    )

    commands = parser.add_subparsers(dest="command", required=True)

    # Crawl command
    crawl = commands.add_parser(
        "crawl",
        help="download a restaurant's homepage and menu pages"
    )

    crawl.add_argument("--camis", help="restaurant ID. With --table, crawls only this restaurant")
    crawl.add_argument("--name", help="restaurant name (single restaurant mode)")
    crawl.add_argument("--url", help="restaurant website (single restaurant mode)")
    crawl.add_argument("--table", type=Path, help="CSV with columns camis, name, url")
    crawl.add_argument("--limit", type=int, help="with --table, crawl at most this many restaurants")
    crawl.add_argument("--force", action="store_true", help="crawl again even if results already exist")
    crawl.add_argument(
        "--render", nargs="?", const="always", default="auto", choices=["auto", "always", "never"],
        help="headless browser for menus built by JavaScript. auto (default): only when a page "
             "looks like an empty shell. always: every page. never: plain downloads only")

    # Extract command
    extract = commands.add_parser(
        "extract",
        help="look for allergen language in saved pages"
    )

    extract_group = extract.add_mutually_exclusive_group(required=True)

    extract_group.add_argument(
        "--camis",
        nargs="+",
        help="one or more restaurant IDs to extract"
    )

    extract_group.add_argument(
        "--table",
        type=Path,
        help="CSV containing restaurants to extract"
    )
    commands.add_parser("summary", help="count how many crawled restaurants needed a headless browser")

    # Clean command
    clean = commands.add_parser(
        "clean",
        help="turn the raw inspection file into one clean row per restaurant"
    )
    clean.add_argument("--input", type=Path, help="raw inspection CSV (default: newest file in data/raw)")
    clean.add_argument("--output-dir", type=Path, help="where to write the table (default: data/cleaned)")
    clean.add_argument(
        "--cutoff-months", type=int,
        help="mark restaurants whose latest inspection is older than this as too old "
             f"(default: {config.INSPECTION_CUTOFF_MONTHS}, set in src/config.py)")

    return parser


def restaurants_from_args(args, parser) -> list:
    if args.table:
        restaurants = load_table(args.table)

        if args.camis:
            restaurants = [
                r for r in restaurants if r["camis"] == args.camis
            ]

            if not restaurants:
                parser.error(
                    f"--camis {args.camis} was not found in {args.table}"
                )

        if args.limit:
            restaurants = restaurants[:args.limit]

        return restaurants

    if not (args.camis and args.name and args.url):
        parser.error(
            "give --camis, --name and --url together, or use --table"
        )

    return [
        {
            "camis": args.camis,
            "name": args.name,
            "url": args.url
        }
    ]


def run_crawl(args, parser) -> None:
    restaurants = restaurants_from_args(args, parser)

    done = skipped = 0
    crawl_fn = None
    if args.render != "never":
        crawl_fn = partial(crawl_site_auto, render_fn=RenderedFetcher(), mode=args.render)

    for restaurant, record in crawl_batch(restaurants, force=args.force, crawl_fn=crawl_fn):
        label = f"{restaurant['camis']} ({restaurant['name']})"

        if record is None:
            skipped += 1
            print(f"{label}: skipped, already crawled (use --force to redo)")
            continue

        done += 1

        files = [p["file"] for p in record["pages"] if p["file"]]
        platforms = ", ".join(record["platforms"]) or "none"

        render = record.get("render") or {}
        note = ""
        if render.get("used"):
            note = ", browser used (found more text)" if render.get("helped") else ", browser used (no gain)"
        elif render.get("needed"):
            note = f", needs browser but it did not run ({render.get('error')})"

        print(
            f"{label}: {record['outcome']}, "
            f"{len(files)} page(s) saved, platforms: {platforms}{note}"
        )

    print(f"\nFinished: {done} crawled, {skipped} skipped.")


def run_extract(args) -> None:
    # Get restaurant IDs from either the CSV or --camis.
    if args.table:
        restaurants = load_table(args.table)
        camis_list = [restaurant["camis"] for restaurant in restaurants]
    else:
        camis_list = args.camis

    done = skipped = 0

    for camis in camis_list:
        try:
            result = analyze_restaurant(camis)
        except FileNotFoundError as error:
            print(f"\n{camis}: {error}")
            skipped += 1
            continue

        done += 1

        print(f"\n{camis}")
        print("  Restaurant-wide results:")
        print(f"    Text length: {result['text_length']} characters "
              f"({result['unique_text_length']} unique, {result['duplicate_page_count']} duplicate page(s))")

        for group, label in config.SIGNAL_LABELS.items():
            total = result["signal_counts"].get(group, 0)
            print(f"    {label}: {'YES' if total else 'no'} ({total} matches)")

        print("\n  Page-level results:")

        for page in result["pages"]:
            print(f"\n    {page['file']}")
            print(f"      URL: {page['url'] or 'Unknown'}")
            print(
                f"      Discovery method: "
                f"{page['discovery_method'] or 'Unknown'}"
            )
            print(f"      Text length: {page['text_length']} characters")
            if page.get("duplicate_of"):
                print(f"      Duplicate of: {page['duplicate_of']} (not counted again)")

            for group, label in config.SIGNAL_LABELS.items():
                total = page["signal_counts"].get(group, 0)
                print(f"      {label}: {'YES' if total else 'no'} ({total} matches)")

        if result["skipped_files"]:
            print(
                f"\n  Could not read: "
                f"{', '.join(result['skipped_files'])}"
            )

    print(f"\nFinished: {done} extracted, {skipped} skipped.")


def run_clean(args) -> None:
    # pandas is only needed here, so crawling still works without it
    from clean import clean_file

    cutoff = args.cutoff_months or config.INSPECTION_CUTOFF_MONTHS
    _, report, paths = clean_file(args.input, args.output_dir, cutoff_months=cutoff)

    print(f"Source: {report['source_file']} (snapshot {report['snapshot_date']})")
    print(f"  Raw rows: {report['raw_rows']} ({report['duplicate_rows_dropped']} exact duplicates dropped)")
    print(f"  Restaurants: {report['restaurants']}")
    print(f"  Missing borough: {report['restaurants_missing_borough']}")
    print(f"  Missing zipcode: {report['restaurants_missing_zipcode']}")
    print(f"  Missing phone: {report['restaurants_missing_phone']}")
    print(f"  No valid coordinates: {report['restaurants_without_valid_coords']}")
    print(f"  No real inspection date: {report['restaurants_without_real_inspection_date']}")
    print(f"\nIn the study: {report['restaurants_in_study']}")
    print(f"  Left out, not yet inspected: {report['excluded_not_yet_inspected']}")
    print(f"  Left out, last inspection before {report['inspection_cutoff_date']} "
          f"({report['inspection_cutoff_months']} months): {report['excluded_inspection_too_old']}")
    print(f"\nWrote {paths['table']}")
    print(f"Wrote {paths['report']}")


def main(argv=None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "crawl":
        run_crawl(args, parser)
    elif args.command == "clean":
        run_clean(args)
    elif args.command == "summary":
        result = render_summary()
        print(f"Restaurants crawled with automatic rendering: {result['restaurants']}")
        print(f"  Needed a browser: {result['needed_browser']}")
        print(f"  Browser actually used: {result['browser_used']}")
        print(f"  Browser found more text: {result['browser_helped']}")
        for reason, count in sorted(result["reasons"].items()):
            print(f"  Reason {reason}: {count}")
    else:
        run_extract(args)


if __name__ == "__main__":
    sys.exit(main())
