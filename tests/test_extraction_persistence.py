import json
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
from extract import extract_with_persistence
from database import (
    connect,
    initialize_database,
    upsert_restaurants,
)


class ExtractionPersistenceTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.root = Path(self.temp_dir.name)
        self.db_path = self.root / "test.db"
        self.run_id = "test_run"

        self.raw_dir = self.root / "raw" / self.run_id
        self.outcomes_dir = self.root / "outcomes" / self.run_id

        patcher = mock.patch.object(
            config, "PROJECT_ROOT", self.root
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        initialize_database(self.db_path)

        self.connection = connect(self.db_path)
        self.addCleanup(self.connection.close)

        self.restaurant = {
            "camis": "test_001",
            "name": "Test Restaurant",
            "url": "https://example.com",
        }

        upsert_restaurants(
            [self.restaurant],
            db_path=self.db_path,
        )

    def run_crawl(self, text="Contains peanuts", force=False):

        def fake_fetch(url):
            return {
                "status": "ok",
                "content_type": "text/html",
                "content": (
                    f"<html><body>{text}</body></html>"
                ).encode("utf-8"),
            }

        results = list(crawl_batch(
            [self.restaurant],
            force=force,
            persist=True,
            run_id=self.run_id,
            db_path=self.db_path,
            raw_dir=self.raw_dir,
            outcomes_dir=self.outcomes_dir,
            fetch_fn=fake_fetch,
            delay=0,
        ))

        return results[0][1]

    def run_extraction(self):
        return extract_with_persistence(
            self.restaurant["camis"],
            run_id=self.run_id,
            db_path=self.db_path,
            raw_dir=self.raw_dir,
            outcomes_dir=self.outcomes_dir,
        )
    def test_extraction_persists_results_and_signals(self):
        crawl = self.run_crawl()
        result = self.run_extraction()

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["crawl_id"], crawl["crawl_id"])

        self.assertGreater(
            result["signal_counts"]["allergen_disclosure"],
            0,
        )

        row = self.connection.execute(
            """
            SELECT status, result_json
            FROM extraction_runs
            WHERE extraction_id = ?
            """,
            (result["extraction_id"],),
        ).fetchone()

        self.assertEqual(row["status"], "completed")
        self.assertEqual(json.loads(row["result_json"]), result)

        count = self.connection.execute(
            """
            SELECT COUNT(*)
            FROM signals
            WHERE extraction_id = ?
            """,
            (result["extraction_id"],),
        ).fetchone()[0]

        self.assertGreater(count, 0)

    def test_extraction_without_completed_crawl(self):
        result = self.run_extraction()

        self.assertIsNone(result)

        count = self.connection.execute(
            "SELECT COUNT(*) FROM extraction_runs"
        ).fetchone()[0]

        self.assertEqual(count, 0)

    def test_extraction_without_signals(self):
        self.run_crawl(text="Welcome to our restaurant")
        result = self.run_extraction()

        self.assertEqual(result["status"], "completed")
        self.assertGreater(result["unique_text_length"], 0)
        self.assertEqual(sum(result["signal_counts"].values()), 0)

        count = self.connection.execute(
            "SELECT COUNT(*) FROM signals"
        ).fetchone()[0]

        self.assertEqual(count, 0)

    def test_extraction_without_signals(self):
        self.run_crawl(text="Welcome to our restaurant")
        result = self.run_extraction()

        self.assertEqual(result["status"], "completed")
        self.assertGreater(result["unique_text_length"], 0)
        self.assertEqual(sum(result["signal_counts"].values()), 0)

        count = self.connection.execute(
            "SELECT COUNT(*) FROM signals"
        ).fetchone()[0]

        self.assertEqual(count, 0)

    def test_extraction_without_website(self):
        self.restaurant["url"] = ""

        upsert_restaurants(
            [self.restaurant],
            db_path=self.db_path,
        )

        self.run_crawl()
        result = self.run_extraction()

        self.assertEqual(result["status"], "not_evaluated")
        self.assertEqual(result["reason"], "no_website")
        self.assertEqual(result["pages"], [])

        row = self.connection.execute(
            """
            SELECT status
            FROM extraction_runs
            WHERE extraction_id = ?
            """,
            (result["extraction_id"],),
        ).fetchone()

        self.assertEqual(row["status"], "not_evaluated")

    def test_extraction_without_readable_text(self):
        self.run_crawl(text="")
        result = self.run_extraction()

        self.assertEqual(result["status"], "not_evaluated")
        self.assertEqual(result["reason"], "no_readable_text")
        self.assertEqual(result["unique_text_length"], 0)

    def test_extraction_uses_latest_crawl(self):
        first = self.run_crawl(text="Contains peanuts")

        second = self.run_crawl(
            text="Welcome to our restaurant",
            force=True,
        )

        result = self.run_extraction()

        self.assertNotEqual(
            first["crawl_id"],
            second["crawl_id"],
        )

        self.assertEqual(
            result["crawl_id"],
            second["crawl_id"],
        )

        self.assertEqual(
            sum(result["signal_counts"].values()),
            0,
        )

    def test_extraction_missing_saved_file(self):
        crawl = self.run_crawl()

        path = (
            self.raw_dir
            / crawl["crawl_id"]
            / self.restaurant["camis"]
            / "page_0.html"
        )

        path.unlink()

        with self.assertRaises(FileNotFoundError):
            self.run_extraction()

        row = self.connection.execute(
            """
            SELECT status, result_json
            FROM extraction_runs
            WHERE crawl_id = ?
            """,
            (crawl["crawl_id"],),
        ).fetchone()

        self.assertEqual(row["status"], "error")

        error = json.loads(row["result_json"])

        self.assertEqual(
            error["error_type"],
            "FileNotFoundError",
        )

