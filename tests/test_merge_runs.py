"""Checks for src/merge_runs.py. No internet or API key needed.

Run from the project folder:
    python -m unittest discover -s tests -v
"""
import csv
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import merge_runs  # noqa: E402

REVIEW = ["name", "camis", "website_type"]
RESULTS = ["camis", "name", "allergen_information_score"]


def write(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def make_run(root, name, camis_scores, results_columns=RESULTS):
    folder = root / name
    folder.mkdir()
    write(folder / "review.csv", REVIEW, [{"name": f"R{c}", "camis": c, "website_type": "own_site"} for c, _ in camis_scores])
    write(folder / "results.csv", results_columns,
          [{"camis": c, "name": f"R{c}", "allergen_information_score": s} for c, s in camis_scores])
    return folder


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_stacks_rows_and_tags_each_with_its_run(self):
        a = make_run(self.tmp, "a", [("1", "4"), ("2", "")])
        b = make_run(self.tmp, "b", [("3", "0")])
        rows = merge_runs.merge_runs([a, b], self.tmp / "out")
        self.assertEqual([(r["camis"], r["sample_run"]) for r in rows], [("1", "a"), ("2", "a"), ("3", "b")])
        _, review = merge_runs.read_csv(self.tmp / "out" / "review.csv")
        self.assertEqual(len(review), 3)

    def test_refuses_a_restaurant_that_is_in_two_runs(self):
        a = make_run(self.tmp, "a", [("1", "4")])
        b = make_run(self.tmp, "b", [("1", "3")])
        with self.assertRaises(SystemExit):
            merge_runs.merge_runs([a, b], self.tmp / "out")

    def test_refuses_runs_with_different_columns(self):
        a = make_run(self.tmp, "a", [("1", "4")])
        b = make_run(self.tmp, "b", [("2", "3")], results_columns=["camis", "name", "allergen_information_score", "extra"])
        with self.assertRaises(SystemExit):
            merge_runs.merge_runs([a, b], self.tmp / "out")

    def test_score_summary_counts_blank_as_not_scored(self):
        s = merge_runs.score_summary([{"allergen_information_score": "4"}, {"allergen_information_score": ""},
                                      {"allergen_information_score": "0"}])
        self.assertEqual((s["restaurants"], s["scored"], s["scores"]["N/A"]), (3, 2, 1))


if __name__ == "__main__":
    unittest.main()
