"""Checks for src/join_results.py. No internet needed.

Run from the project folder:
    python -m unittest discover -s tests -v
"""
import contextlib
import csv
import io
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import join_results as jr  # noqa: E402
from database import initialize_database  # noqa: E402

GROUP_FIELDS = ["camis", "name", "brand_key", "site", "status", "rep_camis", "group_size"]


def group(camis, name, status="eligible", rep=None, size=1, site="a.com"):
    eligible = status == "eligible"
    return {
        "camis": camis, "name": name, "brand_key": name.lower(), "site": site if eligible else "",
        "status": status, "rep_camis": (rep or camis) if eligible else "", "group_size": str(size) if eligible else "",
    }


class DatabaseCase(unittest.TestCase):
    """A real, empty database in a temp folder, filled with hand-made rows."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.db = self.tmp / "test.db"
        initialize_database(self.db)
        self.connection = sqlite3.connect(self.db)
        self.connection.row_factory = sqlite3.Row
        self.addCleanup(self.connection.close)
        with self.connection:
            self.connection.execute("INSERT INTO restaurants (camis, name) VALUES ('1', 'A'), ('2', 'B'), ('3', 'C')")

    def add_crawl(self, crawl_id, camis, run_id="r1", completed_at="2026-12-01T10:00:00",
                  outcome="ok", menu="menu_candidates_retrieved"):
        with self.connection:
            self.connection.execute(
                "INSERT INTO crawl_runs (crawl_id, camis, run_id, started_at, completed_at, outcome, menu_discovery_status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (crawl_id, camis, run_id, completed_at, completed_at, outcome, menu),
            )

    def add_extraction(self, extraction_id, crawl_id, status="completed", created_at="2026-12-01T11:00:00",
                       detector=None, counts=None, reason=None, text_length=100, pages=2, complete_counts=True):
        detector = detector or jr.config.DETECTOR_VERSION
        if status == "completed" and complete_counts:
            counts = {**dict.fromkeys(jr.SIGNAL_GROUPS, 0), **(counts or {})}
        result = {
            "signal_counts": counts if counts is not None else {},
            "unique_text_length": text_length, "unique_page_count": pages, "reason": reason,
        }
        with self.connection:
            self.connection.execute(
                "INSERT INTO extraction_runs (extraction_id, crawl_id, detector_version, created_at, status, result_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (extraction_id, crawl_id, detector, created_at, status, json.dumps(result)),
            )


class LatestResultTests(DatabaseCase):
    def test_reads_counts_and_metadata(self):
        self.add_crawl("c1", "1")
        self.add_extraction("e1", "c1", counts={"named_allergens": 5, "allergen_disclosure": 2})
        found = jr.latest_result(self.connection, "1", "r1")
        self.assertEqual(found["crawl_outcome"], "ok")
        self.assertEqual(found["menu_discovery_status"], "menu_candidates_retrieved")
        self.assertEqual(found["extraction_status"], "completed")
        self.assertEqual(found["detector_version"], jr.config.DETECTOR_VERSION)
        self.assertEqual(found["named_allergens"], 5)
        self.assertEqual(found["allergen_disclosure"], 2)
        self.assertEqual(found["allergen_information_score"], 4)
        self.assertEqual(found["cross_contact"], 0)       # completed and not seen: a real 0

    def test_no_crawl_returns_empty(self):
        self.assertEqual(jr.latest_result(self.connection, "1", "r1"), {})

    def test_other_run_is_ignored(self):
        self.add_crawl("c1", "1", run_id="other")
        self.assertEqual(jr.latest_result(self.connection, "1", "r1"), {})

    def test_unfinished_crawl_is_ignored(self):
        self.add_crawl("c1", "1", outcome="running")
        self.assertEqual(jr.latest_result(self.connection, "1", "r1"), {})

    def test_latest_crawl_wins(self):
        self.add_crawl("old", "1", completed_at="2026-12-01T10:00:00", outcome="http_429", menu="homepage_inaccessible")
        self.add_crawl("new", "1", completed_at="2026-12-02T10:00:00")
        self.add_extraction("e1", "new", counts={"named_allergens": 1})
        found = jr.latest_result(self.connection, "1", "r1")
        self.assertEqual(found["crawl_outcome"], "ok")

    def test_latest_extraction_wins(self):
        self.add_crawl("c1", "1")
        self.add_extraction("e1", "c1", created_at="2026-12-01T11:00:00", counts={"allergy_instructions": 1})
        self.add_extraction("e2", "c1", created_at="2026-12-03T11:00:00", counts={"allergy_instructions": 4})
        found = jr.latest_result(self.connection, "1", "r1")
        self.assertEqual(found["detector_version"], jr.config.DETECTOR_VERSION)
        self.assertEqual(found["allergy_instructions"], 4)

    def test_running_extraction_is_ignored(self):
        self.add_crawl("c1", "1")
        self.add_extraction("e1", "c1", counts={"named_allergens": 3})
        self.add_extraction("e2", "c1", status="running", created_at="2026-12-03T11:00:00")
        self.assertEqual(jr.latest_result(self.connection, "1", "r1")["detector_version"], jr.config.DETECTOR_VERSION)

    def test_crawled_but_not_extracted(self):
        self.add_crawl("c1", "1")
        found = jr.latest_result(self.connection, "1", "r1")
        self.assertEqual(found["crawl_outcome"], "ok")
        self.assertEqual(found["extraction_status"], jr.NOT_EXTRACTED)

    def test_not_evaluated_keeps_counts_empty_not_zero(self):
        self.add_crawl("c1", "1", outcome="http_429", menu="homepage_inaccessible")
        self.add_extraction("e1", "c1", status="not_evaluated", reason="http_429", text_length=0, pages=0)
        found = jr.latest_result(self.connection, "1", "r1")
        self.assertEqual(found["extraction_status"], "not_evaluated")
        self.assertEqual(found["extraction_reason"], "http_429")
        for name in jr.SIGNAL_GROUPS:
            self.assertNotIn(name, found)


    def test_old_version_only_is_not_extracted(self):
        self.add_crawl("c1", "1")
        self.add_extraction("e1", "c1", detector="1.5", counts={"dish_markers": 3}, complete_counts=False)
        found = jr.latest_result(self.connection, "1", "r1")
        self.assertEqual(found["extraction_status"], jr.NOT_EXTRACTED)
        self.assertEqual(found["allergen_information_score"], "")

    def test_newer_old_version_is_ignored(self):
        self.add_crawl("c1", "1")
        self.add_extraction("e1", "c1", counts={"dietary_labels": 1})
        self.add_extraction("e2", "c1", detector="1.5", created_at="2026-12-04T11:00:00")
        found = jr.latest_result(self.connection, "1", "r1")
        self.assertEqual(found["detector_version"], jr.config.DETECTOR_VERSION)
        self.assertEqual(found["allergen_information_score"], 2)

    def test_missing_signal_groups_are_not_zero(self):
        self.add_crawl("c1", "1")
        self.add_extraction("e1", "c1", counts={"named_allergens": 1}, complete_counts=False)
        found = jr.latest_result(self.connection, "1", "r1")
        self.assertEqual(found["extraction_status"], "incomplete_signals")
        self.assertEqual(found["extraction_reason"], "missing_signal_groups")
        self.assertEqual(found["allergen_information_score"], "")


class JoinRowsTests(unittest.TestCase):
    def test_every_restaurant_gets_a_row_in_the_same_order(self):
        groups = [group("1", "A"), group("2", "B", status="no_website"), group("3", "C", status="review_wrong")]
        rows = jr.join_rows(groups, {"1": {"crawl_outcome": "ok"}})
        self.assertEqual([r["camis"] for r in rows], ["1", "2", "3"])
        self.assertEqual([r["status"] for r in rows], ["eligible", "no_website", "review_wrong"])

    def test_group_members_all_get_the_reps_result(self):
        groups = [group("1", "Dunkin", rep="1", size=3), group("2", "Dunkin", rep="1", size=3),
                  group("3", "Dunkin", rep="1", size=3)]
        result = {"1": {"crawl_outcome": "ok", "extraction_status": "completed", "allergen_disclosure": 2, "allergen_information_score": 4}}
        rows = jr.join_rows(groups, result)
        self.assertEqual([r["result_from"] for r in rows], ["self", "group", "group"])
        for row in rows:
            self.assertEqual(row["allergen_disclosure"], 2)
            self.assertEqual(row["allergen_information_score"], 4)
            self.assertEqual(row["rep_camis"], "1")
            self.assertEqual(row["group_size"], "3")

    def test_restaurants_keep_their_own_name_and_camis(self):
        groups = [group("1", "Dunkin", rep="1", size=2), group("2", "Dunkin Branch", rep="1", size=2)]
        rows = jr.join_rows(groups, {"1": {"crawl_outcome": "ok"}})
        self.assertEqual(rows[1]["camis"], "2")
        self.assertEqual(rows[1]["name"], "Dunkin Branch")

    def test_not_crawlable_rows_have_empty_results(self):
        rows = jr.join_rows([group("2", "B", status="no_website")], {})
        self.assertEqual(rows[0]["result_from"], "")
        self.assertEqual(rows[0]["crawl_outcome"], "")
        self.assertEqual(rows[0]["extraction_status"], "")

    def test_crawlable_without_a_finished_crawl_says_not_crawled(self):
        rows = jr.join_rows([group("1", "A")], {})
        self.assertEqual(rows[0]["crawl_outcome"], jr.NOT_CRAWLED)
        self.assertEqual(rows[0]["result_from"], "self")

    def test_rows_do_not_share_state(self):
        shared = {"crawl_outcome": "ok", "named_allergens": 1}
        rows = jr.join_rows([group("1", "A", rep="1", size=2), group("2", "A", rep="1", size=2)], {"1": shared})
        rows[0]["named_allergens"] = 99
        self.assertEqual(rows[1]["named_allergens"], 1)


class CommandLineTests(DatabaseCase):
    def run_main(self, groups, extra=()):
        groups_path = self.tmp / "groups.csv"
        with open(groups_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=GROUP_FIELDS)
            writer.writeheader()
            writer.writerows(groups)
        argv = ["join_results.py", "--run-id", "r1", "--groups", str(groups_path), "--db", str(self.db), *extra]
        out = io.StringIO()
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(out):
            jr.main()
        with open(self.tmp / "results.csv", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f)), out.getvalue()

    def test_end_to_end(self):
        self.add_crawl("c1", "1")
        self.add_extraction("e1", "c1", counts={"named_allergens": 7, "cross_contact": 1})
        self.add_crawl("c2", "3", outcome="http_404", menu="homepage_inaccessible")
        self.add_extraction("e2", "c2", status="not_evaluated", reason="http_404", text_length=0, pages=0)
        groups = [
            group("1", "A", rep="1", size=2), group("2", "A", rep="1", size=2),
            group("3", "C", site="c.com"), group("4", "D", status="no_website"),
        ]
        rows, printed = self.run_main(groups)
        by = {r["camis"]: r for r in rows}
        self.assertEqual(len(rows), 4)
        self.assertEqual(by["2"]["named_allergens"], "7")
        self.assertEqual(by["2"]["result_from"], "group")
        self.assertEqual(by["3"]["extraction_status"], "not_evaluated")
        self.assertEqual(by["3"]["named_allergens"], "")
        self.assertEqual(by["4"]["status"], "no_website")
        self.assertIn("Restaurants: 4", printed)
        self.assertIn("Crawlable (own site, marked correct): 3", printed)
        self.assertIn("crawl http_404: 1", printed)
        self.assertEqual(by["1"]["allergen_information_score"], "3")
        self.assertEqual(by["2"]["allergen_information_score"], "3")
        self.assertEqual(by["3"]["allergen_information_score"], "")
        self.assertEqual(by["4"]["allergen_information_score"], "")
        self.assertIn("Score 3: 2", printed)
        self.assertIn("N/A: 2", printed)

    def test_csv_distinguishes_zero_and_unknown(self):
        self.add_crawl("c1", "1")
        self.add_extraction("e1", "c1")
        self.add_crawl("c2", "2", menu="no_menu_links_found")
        self.add_extraction("e2", "c2")
        rows, printed = self.run_main([group("1", "A"), group("2", "B")])
        self.assertEqual(rows[0]["allergen_information_score"], "0")
        self.assertEqual(rows[1]["allergen_information_score"], "")
        self.assertIn("Score 0: 1", printed)
        self.assertIn("N/A: 1", printed)

    def test_reports_crawlable_restaurants_that_were_never_crawled(self):
        _, printed = self.run_main([group("1", "A")])
        self.assertIn("Crawlable but not crawled in this run: 1", printed)

    def test_reports_crawled_but_not_extracted(self):
        self.add_crawl("c1", "1")
        _, printed = self.run_main([group("1", "A")])
        self.assertIn("not extracted yet: 1", printed)

    def test_does_not_change_the_database(self):
        self.add_crawl("c1", "1")
        self.add_extraction("e1", "c1", counts={"named_allergens": 1})
        before = [tuple(r) for r in self.connection.execute("SELECT * FROM extraction_runs")]
        self.run_main([group("1", "A")])
        after = [tuple(r) for r in self.connection.execute("SELECT * FROM extraction_runs")]
        self.assertEqual(before, after)

    def test_missing_groups_file_stops_with_a_clear_message(self):
        argv = ["join_results.py", "--groups", str(self.tmp / "nope.csv"), "--db", str(self.db)]
        with mock.patch.object(sys, "argv", argv):
            with self.assertRaises(SystemExit) as caught:
                jr.main()
        self.assertIn("group_for_crawl.py", str(caught.exception))

    def test_missing_database_stops_with_a_clear_message(self):
        groups_path = self.tmp / "groups.csv"
        groups_path.write_text(",".join(GROUP_FIELDS) + "\n")
        argv = ["join_results.py", "--groups", str(groups_path), "--db", str(self.tmp / "nope.db")]
        with mock.patch.object(sys, "argv", argv):
            with self.assertRaises(SystemExit) as caught:
                jr.main()
        self.assertIn("crawl and extract", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
