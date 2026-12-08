"""Copy each crawled website's result onto every restaurant in its group.

The crawl runs once per group (through its representative, the lowest camis). This step reads
groups.csv and the database and writes results.csv: one row for EVERY restaurant in the sheet,
with the group's crawl and extraction result copied onto each member. Nothing here calls Google,
crawls, or changes the database.

  python src/join_results.py --run-id random_100_v1
  python src/join_results.py --run-id random_100_v1 --groups path/to/groups.csv

Reads groups.csv from data/processed/places_random_pilot/seed<S>_n<N>/ and writes results.csv next to it.

Restaurants that were never crawled keep their reason in the status column (no_website,
review_wrong, ...) and the result columns stay empty. A restaurant that was crawled but has no
extraction yet shows extraction_status = not_extracted, so run the extract command first.

Counts in results.csv are per restaurant. A chain location shares its group's result, so the
result_from column says whether a row is the representative itself ("self") or got a copy ("group").

Only extraction results matching the current DETECTOR_VERSION in config.py
are used. Restaurants without a current-version extraction are marked
not_extracted.

The allergen_information_score column contains the highest applicable
score from 0 to 4. An empty score means insufficient information to
assign a score, not that allergen information is absent.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import config
from database import connect
from places_sample_pilot import OUT_ROOT, shown

from scoring import calculate_score

SIGNAL_GROUPS = list(config.SIGNAL_PATTERNS)

RESULT_COLUMNS = (
    [
        "camis", "name", "brand_key", "site", "status",
        "rep_camis", "group_size", "result_from",
        "crawl_outcome", "menu_discovery_status",
        "extraction_status", "extraction_reason",
        "detector_version", "unique_text_length",
        "unique_page_count",
    ]
    + SIGNAL_GROUPS
    + ["allergen_information_score"]
)

NOT_CRAWLED = "not_crawled"        # a crawlable restaurant whose representative has no finished crawl
NOT_EXTRACTED = "not_extracted"    # crawled, but extract has not been run for it


def read_groups(path: Path) -> list:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def latest_result(connection, rep_camis: str, run_id: str) -> dict:
    """Return the latest finished crawl and current-version extraction."""

    row = connection.execute(
        """
        SELECT cr.outcome, cr.menu_discovery_status,
               er.status AS extraction_status,
               er.detector_version, er.result_json
        FROM crawl_runs cr
        LEFT JOIN extraction_runs er
               ON er.crawl_id = cr.crawl_id
               AND er.status IN ('completed', 'not_evaluated')
               AND er.detector_version = ?
        WHERE cr.camis = ? AND cr.run_id = ?
          AND cr.completed_at IS NOT NULL
          AND cr.outcome NOT IN ('running', 'error')
        ORDER BY cr.completed_at DESC, cr.rowid DESC,
                 er.created_at DESC, er.rowid DESC
        LIMIT 1
        """,
        (config.DETECTOR_VERSION, rep_camis, run_id),
    ).fetchone()

    if row is None:
        return {}

    result = {
        "crawl_outcome": row["outcome"],
        "menu_discovery_status": row["menu_discovery_status"] or "",
        "extraction_status": row["extraction_status"] or NOT_EXTRACTED,
        "extraction_reason": "",
        "detector_version": row["detector_version"] or "",
        "unique_text_length": "",
        "unique_page_count": "",
        "allergen_information_score": "",
    }

    if row["result_json"]:
        extraction = json.loads(row["result_json"])
        counts = extraction.get("signal_counts") or {}

        result["extraction_reason"] = extraction.get("reason") or ""
        result["unique_text_length"] = extraction.get(
            "unique_text_length", ""
        )
        result["unique_page_count"] = extraction.get(
            "unique_page_count", ""
        )

        if row["extraction_status"] == "completed":
            # Do not interpret missing signal groups as zero matches.
            if not all(group in counts for group in SIGNAL_GROUPS):
                result["extraction_status"] = "incomplete_signals"
                result["extraction_reason"] = "missing_signal_groups"
                return result

            for group in SIGNAL_GROUPS:
                result[group] = counts[group]

            score = calculate_score(result)

            if score is not None:
                result["allergen_information_score"] = score

    return result

def join_rows(groups: list, results: dict) -> list:
    """One output row per restaurant. `results` maps a representative's camis to its result."""
    rows = []
    for group in groups:
        row = {column: "" for column in RESULT_COLUMNS}
        for column in ("camis", "name", "brand_key", "site", "status", "rep_camis", "group_size"):
            row[column] = group.get(column, "")
        rep = group.get("rep_camis", "")
        if group.get("status") == "eligible" and rep:
            row["result_from"] = "self" if rep == group["camis"] else "group"
            found = results.get(rep)
            if found:
                row.update(found)
            else:
                row["crawl_outcome"] = NOT_CRAWLED
        rows.append(row)
    return rows


def describe(rows: list) -> str:
    crawlable = [r for r in rows if r["status"] == "eligible"]
    crawled = [r for r in crawlable if r["crawl_outcome"] not in ("", NOT_CRAWLED)]
    lines = [
        f"Restaurants: {len(rows)}",
        f"  Crawlable (own site, marked correct): {len(crawlable)}",
        f"  Have a finished crawl: {len(crawled)}",
    ]
    for outcome, count in Counter(r["crawl_outcome"] for r in crawled).most_common():
        lines.append(f"    crawl {outcome}: {count}")
    for state, count in Counter(r["extraction_status"] for r in crawled).most_common():
        lines.append(f"    extraction {state}: {count}")
    missing = sum(1 for r in crawlable if r["crawl_outcome"] == NOT_CRAWLED)
    if missing:
        lines.append(f"  Crawlable but not crawled in this run: {missing}")
    waiting = sum(1 for r in crawled if r["extraction_status"] == NOT_EXTRACTED)
    if waiting:
        lines.append(f"  Crawled but not extracted yet: {waiting} (run the extract command)")
    shared = sum(1 for r in crawlable if r["result_from"] == "group")
    lines.append(f"  Rows that got a copy of another restaurant's result: {shared}")
    others = Counter(
        r["status"] for r in rows
        if r["status"] != "eligible"
    )

    for reason, count in others.most_common():
        lines.append(f"  Not crawled, {reason}: {count}")

    lines.append("Allergen Information Score distribution:")

    for score in range(5):
        count = sum(
            1 for r in rows
            if r["allergen_information_score"] == score
        )
        lines.append(f"  Score {score}: {count}")

    unknown = sum(
        1 for r in rows
        if r["allergen_information_score"] == ""
    )
    lines.append(f"  N/A: {unknown}")

    return "\n".join(lines)


def write_csv(path: Path, rows: list) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RESULT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--run-id", default=config.RUN_ID, help="the crawl and extract run to read")
    p.add_argument("--n", type=int, default=100, help="sample size the sheet was made with (default 100)")
    p.add_argument("--seed", type=int, default=42, help="seed the sheet was made with (default 42)")
    p.add_argument("--groups", type=Path, help="groups.csv to read (default: the pilot folder for --seed and --n)")
    p.add_argument("--db", type=Path, default=config.DATABASE_PATH, help="SQLite database to read")
    p.add_argument("--output", type=Path, help="where to write results.csv (default: next to groups.csv)")
    args = p.parse_args()

    groups_path = args.groups or OUT_ROOT / f"seed{args.seed}_n{args.n}" / "groups.csv"
    if not groups_path.exists():
        raise SystemExit(f"{groups_path} not found. Run group_for_crawl.py first.")
    if not Path(args.db).exists():
        raise SystemExit(f"{args.db} not found. Run crawl and extract first.")

    groups = read_groups(groups_path)
    reps = {g["rep_camis"] for g in groups if g.get("status") == "eligible" and g.get("rep_camis")}

    connection = connect(args.db)
    try:
        results = {}
        for rep in sorted(reps):
            found = latest_result(connection, rep, args.run_id)
            if found:
                results[rep] = found
    finally:
        connection.close()

    rows = join_rows(groups, results)
    output = args.output or groups_path.parent / "results.csv"
    write_csv(output, rows)

    print(describe(rows))
    print(f"\nSaved: {shown(output)}")


if __name__ == "__main__":
    main()
