
"""Integration tests for database-backed crawling."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(
    0,
    str(Path(__file__).resolve().parent.parent / "src"),
)

import config
from crawl import crawl_batch
from database import (
    connect,
    initialize_database,
    upsert_restaurants,
    has_completed_crawl,
)


class CrawlPersistenceTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.root = Path(self.temp_dir.name)
        self.db_path = self.root / "test.db"
        self.raw_dir = self.root / "raw"
        self.outcomes_dir = self.root / "outcomes"
        self.run_id = "test_run"

        # Treat the temporary directory as the project root.
        patcher = mock.patch.object(
            config, "PROJECT_ROOT", self.root
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        initialize_database(self.db_path)

        self.restaurant = {
            "camis": "test_001",
            "name": "Test Restaurant",
            "url": "https://example.com",
        }

        upsert_restaurants(
            [self.restaurant],
            self.db_path,
        )

        self.connection = connect(self.db_path)
        self.addCleanup(self.connection.close)

    def fake_fetch(self, url):
        return {
            "status": "ok",
            "content_type": "text/html",
            "content": b"<html><body>Contains peanuts</body></html>",
        }

    def run_crawl(self, force=False, **kwargs):
        options = {
            "force": force,
            "persist": True,
            "run_id": self.run_id,
            "db_path": self.db_path,
            "raw_dir": self.raw_dir,
            "outcomes_dir": self.outcomes_dir,
            "fetch_fn": self.fake_fetch,
            "delay": 0,
        }

        options.update(kwargs)

        return list(
            crawl_batch([self.restaurant], **options)
        )[0][1]


    def test_crawl_persists_results(self):
        record = self.run_crawl()
        crawl_id = record["crawl_id"]

        crawl = self.connection.execute(
            "SELECT * FROM crawl_runs WHERE crawl_id = ?",
            (crawl_id,),
        ).fetchone()

        self.assertIsNotNone(crawl)
        self.assertEqual(crawl["outcome"], "ok")
        self.assertEqual(crawl["run_id"], self.run_id)
        self.assertIsNotNone(crawl["completed_at"])

        pages = self.connection.execute(
            "SELECT * FROM pages WHERE crawl_id = ?",
            (crawl_id,),
        ).fetchall()

        self.assertEqual(len(pages), 1)

        saved_file = self.root / pages[0]["file_path"]

        self.assertTrue(saved_file.is_file())
        self.assertIn(
            "Contains peanuts",
            saved_file.read_text(),
        )

        outcome_file = (
            self.outcomes_dir
            / crawl_id
            / "test_001.json"
        )

        self.assertTrue(outcome_file.is_file())


    def test_completed_crawl_is_skipped(self):
        self.run_crawl()

        with mock.patch.object(
            self, "fake_fetch"
        ) as fetch:
            second_record = self.run_crawl()

            fetch.assert_not_called()

        self.assertIsNone(second_record)

        count = self.connection.execute(
            "SELECT COUNT(*) FROM crawl_runs"
        ).fetchone()[0]

        self.assertEqual(count, 1)

    def test_force_preserves_crawl_history(self):
        first = self.run_crawl()

        def updated_fetch(url):
            return {
                "status": "ok",
                "content_type": "text/html",
                "content": b"<html><body>Contains milk</body></html>",
            }

        second = self.run_crawl(
            force=True,
            fetch_fn=updated_fetch,
        )

        self.assertNotEqual(
            first["crawl_id"],
            second["crawl_id"],
        )

        first_file = (
            self.raw_dir
            / first["crawl_id"]
            / "test_001"
            / "page_0.html"
        )

        second_file = (
            self.raw_dir
            / second["crawl_id"]
            / "test_001"
            / "page_0.html"
        )

        self.assertTrue(first_file.is_file())
        self.assertTrue(second_file.is_file())

        self.assertIn(
            "Contains peanuts",
            first_file.read_text(),
        )

        self.assertIn(
            "Contains milk",
            second_file.read_text(),
        )

        count = self.connection.execute(
            "SELECT COUNT(*) FROM crawl_runs"
        ).fetchone()[0]

        self.assertEqual(count, 2)

        page_count = self.connection.execute(
            "SELECT COUNT(*) FROM pages"
        ).fetchone()[0]

        self.assertEqual(page_count, 2)

    def test_failed_crawl_can_be_retried(self):
        def broken_fetch(url):
            raise RuntimeError("Simulated crawler failure")

        error_record = self.run_crawl(fetch_fn=broken_fetch)

        self.assertEqual(error_record["outcome"], "error")
        self.assertEqual(error_record["error_type"], "RuntimeError")
        self.assertEqual(
            error_record["error_message"],
            "Simulated crawler failure",
        )

        failed = self.connection.execute(
            "SELECT * FROM crawl_runs"
        ).fetchone()

        self.assertEqual(failed["outcome"], "error")
        self.assertIsNotNone(failed["completed_at"])

        self.assertFalse(
            has_completed_crawl(
                "test_001",
                run_id=self.run_id,
                db_path=self.db_path,
            )
        )

        record = self.run_crawl()

        self.assertEqual(record["outcome"], "ok")

        count = self.connection.execute(
            "SELECT COUNT(*) FROM crawl_runs"
        ).fetchone()[0]

        self.assertEqual(count, 2)

    def test_new_run_allows_another_crawl(self):
        first = self.run_crawl()

        second = self.run_crawl(
            run_id="another_test_run",
            raw_dir=self.root / "raw_second_run",
            outcomes_dir=self.root / "outcomes_second_run",
        )

        self.assertIsNotNone(second)

        self.assertNotEqual(
            first["crawl_id"],
            second["crawl_id"],
        )

        self.assertEqual(
            second["run_id"],
            "another_test_run",
        )

        count = self.connection.execute(
            "SELECT COUNT(DISTINCT run_id) FROM crawl_runs"
        ).fetchone()[0]

        self.assertEqual(count, 2)

