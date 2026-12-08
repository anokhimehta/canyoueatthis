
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

import csv
import json
import logging
import sys
from contextlib import contextmanager
from functools import partial
from pathlib import Path
import argparse
from collections import Counter


import config
from crawl import crawl_batch
from extract import extract_with_persistence
from render import crawl_site_isolated, render_summary
from database import initialize_database, upsert_restaurants



def load_table(path: Path) -> list:
    """Read restaurant records from a CSV."""

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        if reader.fieldnames is None:
            raise ValueError(f"{path} is empty")

        columns = {
            name.strip().lower(): name
            for name in reader.fieldnames
        }

        missing = {"camis", "name", "url"} - set(columns)

        if missing:
            raise ValueError(
                f"{path} is missing column(s): "
                f"{', '.join(sorted(missing))}"
            )

        restaurants = []

        for row in reader:
            restaurant = {
                "camis": row[columns["camis"]].strip(),
                "name": row[columns["name"]].strip(),
                "url": (row[columns["url"]] or "").strip(),
            }

            for field in ("borough", "cuisine", "zip_code"):
                if field in columns:
                    restaurant[field] = (
                        row[columns[field]] or ""
                    ).strip() or None

            restaurants.append(restaurant)

        return restaurants

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Crawl restaurant websites and look for allergen information."
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    # Crawl command
    crawl = commands.add_parser(
        "crawl",
        help="download a restaurant's homepage and menu pages",
    )

    crawl.add_argument(
        "--camis",
        help="restaurant ID. With --table, crawls only this restaurant",
    )
    crawl.add_argument("--name", help="restaurant name")
    crawl.add_argument("--url", help="restaurant website")
    crawl.add_argument(
        "--table",
        type=Path,
        help="CSV with columns camis, name, url",
    )
    crawl.add_argument(
        "--limit",
        type=int,
        help="with --table, crawl at most this many restaurants",
    )
    crawl.add_argument(
        "--force",
        action="store_true",
        help="crawl again even if results already exist",
    )
    crawl.add_argument(
        "--render",
        nargs="?",
        const="always",
        default="auto",
        choices=["auto", "always", "never"],
        help="headless browser rendering mode",
    )
    crawl.add_argument(
        "--run-id",
        default=config.RUN_ID,
        help="Identifier for this crawl batch",
    )
    crawl.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Number of concurrent restaurant crawls (default: 1)",
    )

    # Extract command
    extract = commands.add_parser(
        "extract",
        help="look for allergen language in saved pages",
    )

    extract_group = extract.add_mutually_exclusive_group(
        required=True
    )

    extract_group.add_argument(
        "--camis",
        nargs="+",
        help="one or more restaurant IDs to extract",
    )
    extract_group.add_argument(
        "--table",
        type=Path,
        help="CSV containing restaurants to extract",
    )
    extract.add_argument(
        "--run-id",
        default=config.RUN_ID,
        help="Identifier of the crawl batch to analyze",
    )
    extract.add_argument(
        "--verbose",
        action="store_true",
        help="print every restaurant's full results to the terminal "
             "(they are always written to extract_log.txt in the run folder)",
    )

    # Summary command
    summary = commands.add_parser(
        "summary",
        help="summarize browser usage across crawl attempts",
    )

    summary.add_argument(
        "--run-id",
        default=config.RUN_ID,
        help="Identifier of the crawl batch to summarize",
    )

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

    if args.workers < 1:
        parser.error("--workers must be at least 1")

    run_id = args.run_id

    raw_dir = config.PROJECT_ROOT / "data" / "raw" / run_id
    outcomes_dir = config.PROJECT_ROOT / "data" / "outcomes" / run_id

    initialize_database()
    upsert_restaurants(restaurants)

    done = skipped = failed = 0
    
    crawl_fn = None

    if args.render != "never":
        crawl_fn = partial(
            crawl_site_isolated,
            mode=args.render,
        )

    if args.render != "never":
        crawl_fn = partial(crawl_site_isolated, mode=args.render)

    for restaurant, record in crawl_batch(
        restaurants,
        force=args.force,
        crawl_fn=crawl_fn,
        persist=True,
        run_id=run_id,
        raw_dir=raw_dir,
        outcomes_dir=outcomes_dir,
        workers=args.workers,
    ):
        label = f"{restaurant['camis']} ({restaurant['name']})"

        if record is None:
            skipped += 1
            print(f"{label}: skipped, already crawled (use --force to redo)")
            continue

        if record["outcome"] == "error":
            failed += 1
            print(
                f"{label}: failed - "
                f"{record.get('error_type', 'Error')}: "
                f"{record.get('error_message', 'Unknown error')}"
            )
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

    print(
        f"\nFinished: {done} crawled, "
        f"{skipped} skipped, {failed} failed."
    )

PROGRESS_EVERY = 50  # print one progress line per this many restaurants


def format_extraction(camis: str, output_file: Path, result: dict) -> list:
    """The full per-restaurant report, as lines of text."""
    lines = [
        f"\n{camis}",
        f"  Saved processed results: {output_file}",
        f"  Extraction status: {result['status']}",
        f"  Crawl outcome: {result['crawl_outcome']}",
        f"  Menu discovery: {result['menu_discovery_status']}",
    ]

    if result["status"] == "not_evaluated":
        lines.append(f"  Reason: {result['reason']}")
        return lines

    lines.append("  Restaurant-wide results:")
    lines.append(
        f"    Text length: {result['text_length']} characters "
        f"({result['unique_text_length']} unique, "
        f"{result['duplicate_page_count']} duplicate page(s))"
    )

    for group, label in config.SIGNAL_LABELS.items():
        total = result["signal_counts"].get(group, 0)
        lines.append(f"    {label}: {'YES' if total else 'no'} ({total} matches)")

    lines.append("\n  Page-level results:")

    for page in result["pages"]:
        lines.append(f"\n    {page['file']}")
        lines.append(f"      URL: {page['url'] or 'Unknown'}")
        lines.append(f"      Discovery method: {page['discovery_method'] or 'Unknown'}")
        lines.append(f"      Text length: {page['text_length']} characters")

        if page.get("duplicate_of"):
            lines.append(f"      Duplicate of: {page['duplicate_of']} (not counted again)")

        for group, label in config.SIGNAL_LABELS.items():
            total = page["signal_counts"].get(group, 0)
            lines.append(f"      {label}: {'YES' if total else 'no'} ({total} matches)")

    if result["skipped_files"]:
        lines.append(f"\n  Could not read: {', '.join(result['skipped_files'])}")

    return lines


class WarningLog(logging.FileHandler):
    """Collect library warnings (pypdf, fontTools, ...) in a file and count them.

    The file is only created if there is something to write.
    """

    def __init__(self, path):
        super().__init__(path, mode="w", encoding="utf-8", delay=True)
        self.count = 0
        self.camis = ""
        self.setLevel(logging.WARNING)
        self.setFormatter(logging.Formatter("[%(camis)s] %(name)s: %(message)s"))

    def emit(self, record):
        self.count += 1
        record.camis = self.camis
        super().emit(record)


@contextmanager
def capture_warnings(path):
    """Send warnings raised while this block runs to a file, not the terminal."""
    handler = WarningLog(path)
    root = logging.getLogger()
    root.addHandler(handler)
    logging.captureWarnings(True)
    try:
        yield handler
    finally:
        logging.captureWarnings(False)
        root.removeHandler(handler)
        handler.close()


def run_extract(args) -> None:
    initialize_database()

    run_id = args.run_id

    raw_dir = config.PROJECT_ROOT / "data" / "raw" / run_id
    outcomes_dir = config.PROJECT_ROOT / "data" / "outcomes" / run_id
    processed_dir = config.PROJECT_ROOT / "data" / "processed" / run_id

    processed_dir.mkdir(parents=True, exist_ok=True)

    # Get restaurant IDs from either the CSV or --camis.
    if args.table:
        restaurants = load_table(args.table)
        camis_list = [
            restaurant["camis"]
            for restaurant in restaurants
        ]
    else:
        camis_list = args.camis

    # The full report for every restaurant goes in this file. The terminal
    # gets progress and a summary, unless --verbose asks for everything.
    log_path = processed_dir / "extract_log.txt"
    warnings_path = processed_dir / "extract_warnings.txt"
    # The file is only created when there is a warning, so clear any left over from an earlier run.
    warnings_path.unlink(missing_ok=True)
    total = len(camis_list)
    verbose = getattr(args, "verbose", False)

    done = skipped = not_evaluated = failed = 0
    not_evaluated_reasons = Counter()

    print(f"Extracting {total} restaurant(s) from run {run_id}. Full details: {log_path}")

    with open(log_path, "w", encoding="utf-8") as log, \
            capture_warnings(warnings_path) as warnings_log:

        def report(lines, to_terminal):
            text = "\n".join(lines)
            log.write(text + "\n")
            if to_terminal:
                print(text)

        for position, camis in enumerate(camis_list, start=1):
            warnings_log.camis = camis
            try:
                result = extract_with_persistence(
                    camis,
                    run_id=run_id,
                    raw_dir=raw_dir,
                    outcomes_dir=outcomes_dir,
                )

                if result is None:
                    report([f"\n{camis}: no completed crawl in {run_id}"], True)
                    skipped += 1
                    continue

                # Preserve the JSON output for each extraction attempt.
                output_dir = (
                    processed_dir
                    / result["crawl_id"]
                    / result["extraction_id"]
                )

                output_dir.mkdir(parents=True, exist_ok=True)

                output_file = output_dir / f"{camis}.json"

                output_file.write_text(
                    json.dumps(result, indent=2),
                    encoding="utf-8",
                )

            except Exception as error:
                report([f"\n{camis}: extraction failed: {error}"], True)
                failed += 1
                continue

            report(format_extraction(camis, output_file, result), verbose)

            if result["status"] == "not_evaluated":
                not_evaluated += 1
                not_evaluated_reasons[result["reason"]] += 1
            else:
                done += 1

            if not verbose and (position % PROGRESS_EVERY == 0 or position == total):
                print(f"  {position}/{total} restaurants processed")

    summary = (
        f"\nFinished: {done} extracted, "
        f"{not_evaluated} not evaluated, "
        f"{skipped} skipped, {failed} failed."
    )
    print(summary)

    if not_evaluated_reasons:
        print("Not evaluated, by reason:")
        for reason, count in not_evaluated_reasons.most_common():
            print(f"  {reason}: {count}")

    if warnings_log.count:
        print(
            f"{warnings_log.count} warning(s) from reading PDFs and fonts: "
            f"{warnings_path}"
        )

    print(f"Full details for every restaurant: {log_path}")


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
    for reason in config.VENUE_REASONS:
        print(f"  Left out, {reason.replace('_', ' ')} (by name): {report['excluded_' + reason]}")
    print(f"\nWrote {paths['table']}")
    print(f"Wrote {paths['report']}")
    print(f"Wrote {paths['venues']} (check this list of restaurants left out by name)")


def main(argv=None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "crawl":
        run_crawl(args, parser)
    elif args.command == "clean":
        run_clean(args)
    elif args.command == "summary":
        outcomes_dir = (
            config.PROJECT_ROOT
            / "data"
            / "outcomes"
            / args.run_id
        )

        result = render_summary(outcomes_dir=outcomes_dir)
        print(
            f"Crawl attempts with render metadata: "
            f"{result['restaurants']}"
        )
        print(f"  Needed a browser: {result['needed_browser']}")
        print(f"  Browser actually used: {result['browser_used']}")
        print(f"  Browser found more text: {result['browser_helped']}")
        for reason, count in sorted(result["reasons"].items()):
            print(f"  Reason {reason}: {count}")
    else:
        run_extract(args)


if __name__ == "__main__":
    sys.exit(main())
