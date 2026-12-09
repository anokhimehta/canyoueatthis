"""Combine the review.csv and results.csv of several random-sample runs into one folder.

Each run keeps its own folder (seed<S>_n<N>). This writes a combined review.csv and results.csv, so the
funnel and the map can report one larger sample. It reads the run folders and changes nothing in them.

  python src/merge_runs.py                                   # seed7_n1000 + seed8_n6000 -> merged/
  python src/merge_runs.py --runs seed7_n1000 seed8_n6000 --out merged

Rules it checks before writing:
  - every run must have the same columns, so rows can be stacked
  - no restaurant (camis) may appear in two runs, so nobody is counted twice
A sample_run column is added to every row so results can still be compared run by run.
Crawl groups stay within their own run, so a brand crawled in two runs counts as two groups.

Then:
  python src/funnel.py --dir data/processed/places_random_pilot/merged
  python src/build_map.py --results data/processed/places_random_pilot/merged/results.csv
"""
import argparse
import csv
from collections import Counter
from pathlib import Path

from places_sample_pilot import OUT_ROOT, shown

FILES = ["review.csv", "results.csv"]
RUN_COLUMN = "sample_run"


def read_csv(path: Path) -> tuple:
    """(column names, rows) of one CSV file."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def merge_file(run_dirs: list, filename: str) -> tuple:
    """Stack one file from every run. Returns (columns, rows) with a sample_run column added."""
    columns, merged, seen = None, [], {}
    for run_dir in run_dirs:
        path = run_dir / filename
        if not path.exists():
            raise SystemExit(f"{shown(path)} not found. Finish that run first.")
        run_columns, rows = read_csv(path)
        if columns is None:
            columns = run_columns
        elif run_columns != columns:
            raise SystemExit(f"{shown(path)} has different columns from {shown(run_dirs[0] / filename)}. "
                             "Re-run join_results.py so every run uses the same columns.")
        for row in rows:
            camis = row["camis"]
            if camis in seen:
                raise SystemExit(f"Restaurant {camis} is in both {seen[camis]} and {run_dir.name} ({filename}). "
                                 "Draw the second sample with --exclude so the runs do not overlap.")
            seen[camis] = run_dir.name
            merged.append({**row, RUN_COLUMN: run_dir.name})
    return columns + [RUN_COLUMN], merged


def write_csv(path: Path, columns: list, rows: list) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def score_summary(rows: list) -> dict:
    """Restaurants, how many have a score, and the count at each score, for a list of results rows."""
    scores = Counter((r.get("allergen_information_score") or "").strip() or "N/A" for r in rows)
    scored = len(rows) - scores.get("N/A", 0)
    return {"restaurants": len(rows), "scored": scored, "scores": scores}


def describe(name: str, rows: list) -> str:
    s = score_summary(rows)
    share = f"{s['scored'] / s['restaurants']:.0%}" if s["restaurants"] else "n/a"
    top = f"{s['scores'].get('4', 0) / s['scored']:.0%}" if s["scored"] else "n/a"
    counts = ", ".join(f"{k}: {s['scores'].get(k, 0)}" for k in ["0", "1", "2", "3", "4", "N/A"])
    return f"  {name:<14} {s['restaurants']:>5} restaurants, {s['scored']:>5} scored ({share}), score 4 is {top} of scored | {counts}"


def merge_runs(run_dirs: list, out_dir: Path) -> dict:
    """Write the merged review.csv and results.csv to out_dir. Returns the merged results rows."""
    out_dir.mkdir(parents=True, exist_ok=True)
    merged_results = []
    for filename in FILES:
        columns, rows = merge_file(run_dirs, filename)
        write_csv(out_dir / filename, columns, rows)
        if filename == "results.csv":
            merged_results = rows
    return merged_results


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--runs", nargs="+", default=["seed7_n1000", "seed8_n6000"],
                   help="run folders inside data/processed/places_random_pilot (default: seed7_n1000 seed8_n6000)")
    p.add_argument("--out", default="merged", help="name of the combined folder (default: merged)")
    args = p.parse_args()

    run_dirs = [OUT_ROOT / name for name in args.runs]
    out_dir = OUT_ROOT / args.out
    if out_dir in run_dirs:
        raise SystemExit("--out must be a new folder, not one of the runs.")

    rows = merge_runs(run_dirs, out_dir)
    print(f"Merged {len(run_dirs)} runs into {shown(out_dir)}")
    for name in args.runs:
        print(describe(name, [r for r in rows if r[RUN_COLUMN] == name]))
    print(describe("combined", rows))
    print(f"\nNext:\n  python src/funnel.py --dir {shown(out_dir)}\n  python src/build_map.py --results {shown(out_dir / 'results.csv')}")


if __name__ == "__main__":
    main()
