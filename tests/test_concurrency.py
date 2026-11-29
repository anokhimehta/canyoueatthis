import sys
import time
import tempfile
import unittest
from pathlib import Path
from threading import Barrier, Lock
from unittest.mock import patch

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
)


class ConcurrentCrawlTests(unittest.TestCase):

    def setUp(self):
        self.restaurants = [
            {
                "camis": "test_001",
                "name": "Restaurant A",
                "url": "https://restaurant-a.com",
            },
            {
                "camis": "test_002",
                "name": "Restaurant B",
                "url": "https://restaurant-b.com",
            },
        ]

    def test_restaurants_run_concurrently(self):
        barrier = Barrier(2)

        def fake_crawl(restaurant, **kwargs):
            barrier.wait(timeout=5)
            return restaurant, {"outcome": "ok"}

        with patch("crawl._crawl_one", side_effect=fake_crawl):
            results = list(
                crawl_batch(self.restaurants, workers=2)
            )

        self.assertEqual(len(results), 2)

        for restaurant, record in results:
            self.assertEqual(record["outcome"], "ok")

    def test_one_failure_does_not_stop_batch(self):
        def fake_crawl(restaurant, **kwargs):
            if restaurant["camis"] == "test_001":
                raise RuntimeError("Simulated failure")

            return restaurant, {"outcome": "ok"}

        with patch("crawl._crawl_one", side_effect=fake_crawl):
            results = dict(
                (restaurant["camis"], record)
                for restaurant, record in crawl_batch(
                    self.restaurants,
                    workers=2,
                )
            )

        self.assertEqual(len(results), 2)
        self.assertEqual(results["test_001"]["outcome"], "error")
        self.assertEqual(results["test_002"]["outcome"], "ok")

    def test_invalid_worker_count(self):
        for workers in (0, -1):
            with self.subTest(workers=workers):
                with self.assertRaises(ValueError):
                    list(
                        crawl_batch(
                            self.restaurants,
                            workers=workers,
                        )
                    )

    def test_same_domain_crawls_do_not_overlap(self):
        self.restaurants[0]["url"] = "https://example.com/location-a"
        self.restaurants[1]["url"] = "https://www.example.com/location-b"

        active = 0
        max_active = 0
        counter_lock = Lock()

        def fake_crawl(restaurant, **kwargs):
            nonlocal active, max_active

            with counter_lock:
                active += 1
                max_active = max(max_active, active)

            time.sleep(0.1)

            with counter_lock:
                active -= 1

            return restaurant, {"outcome": "ok"}

        with patch("crawl._crawl_one", side_effect=fake_crawl):
            results = list(
                crawl_batch(self.restaurants, workers=2)
            )

        self.assertEqual(len(results), 2)
        self.assertEqual(max_active, 1)

        for restaurant, record in results:
            self.assertEqual(record["outcome"], "ok")

    def test_concurrent_crawls_persist_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            db_path = root / "restaurants.db"

            initialize_database(db_path=db_path)

            upsert_restaurants(
                self.restaurants,
                db_path=db_path,
            )

            def fake_fetch(url):
                return {
                    "status": "ok",
                    "content_type": "text/html",
                    "content": b"<html><body>Contains peanuts</body></html>",
                }

            options = {
                "workers": 2,
                "persist": True,
                "run_id": "concurrency_test",
                "db_path": db_path,
                "raw_dir": root / "raw",
                "outcomes_dir": root / "outcomes",
                "fetch_fn": fake_fetch,
                "delay": 0,
            }

            with patch.object(config, "PROJECT_ROOT", root):
                results = list(
                    crawl_batch(self.restaurants, **options)
                )

                repeated = list(
                    crawl_batch(self.restaurants, **options)
                )

            self.assertEqual(len(results), 2)

            for restaurant, record in results:
                self.assertEqual(record["outcome"], "ok")

            connection = connect(db_path)

            try:
                crawls = connection.execute(
                    "SELECT * FROM crawl_runs"
                ).fetchall()

                self.assertEqual(len(crawls), 2)

                for crawl in crawls:
                    self.assertEqual(crawl["outcome"], "ok")
                    self.assertIsNotNone(crawl["completed_at"])

                page_count = connection.execute(
                    "SELECT COUNT(*) FROM pages"
                ).fetchone()[0]

                self.assertGreaterEqual(page_count, 2)

            finally:
                connection.close()

            self.assertEqual(len(repeated), 2)

            for restaurant, record in repeated:
                self.assertIsNone(record)


if __name__ == "__main__":
    unittest.main()