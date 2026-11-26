
"""Tests for SQLite database initialization and constraints."""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path


sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "src")
)

from database import connect, initialize_database, upsert_restaurants

class DatabaseTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.db_path = Path(self.temp_dir.name) / "test.db"

        initialize_database(self.db_path)

        self.connection = connect(self.db_path)
        self.addCleanup(self.connection.close)

    def insert_restaurant(self):
        self.connection.execute(
            """
            INSERT INTO restaurants (camis, name, website_url)
            VALUES (?, ?, ?)
            """,
            ("test_001", "Test Restaurant", "https://example.com"),
        )

    def insert_crawl(self, crawl_id, camis="test_001"):
        self.connection.execute(
            """
            INSERT INTO crawl_runs (
                crawl_id, camis, run_id, started_at, outcome
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                crawl_id,
                camis,
                "test_run",
                "2026-11-26T12:00:00Z",
                "success",
            ),
        )

    def test_initialization_creates_all_tables(self):
        rows = self.connection.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type = 'table'
            """
        ).fetchall()

        tables = {row["name"] for row in rows}

        self.assertEqual(
            tables,
            {
                "restaurants",
                "crawl_runs",
                "pages",
                "extraction_runs",
                "signals",
            },
        )

    def test_initialization_preserves_existing_data(self):
        self.insert_restaurant()
        self.connection.commit()

        initialize_database(self.db_path)

        row = self.connection.execute(
            "SELECT name FROM restaurants WHERE camis = ?",
            ("test_001",),
        ).fetchone()

        self.assertEqual(row["name"], "Test Restaurant")

    def test_foreign_keys_are_enabled(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert_crawl("crawl_001", "nonexistent")

    def test_duplicate_camis_is_rejected(self):
        self.insert_restaurant()

        with self.assertRaises(sqlite3.IntegrityError):
            self.insert_restaurant()

    def test_restaurant_can_have_multiple_crawls(self):
        self.insert_restaurant()

        self.insert_crawl("crawl_001")
        self.insert_crawl("crawl_002")

        row = self.connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM crawl_runs
            WHERE camis = ?
            """,
            ("test_001",),
        ).fetchone()

        self.assertEqual(row["total"], 2)


    def test_upsert_inserts_restaurants(self):
        restaurants = [
            {
                "camis": "test_001",
                "name": "Restaurant One",
                "url": "https://example.com",
            },
            {
                "camis": "test_002",
                "name": "Restaurant Two",
                "url": "https://example.org",
            },
        ]

        upsert_restaurants(restaurants, self.db_path)

        rows = self.connection.execute(
            "SELECT * FROM restaurants"
        ).fetchall()

        self.assertEqual(len(rows), 2)

    def test_upsert_updates_without_duplicates(self):
        restaurant = {
            "camis": "test_001",
            "name": "Original Name",
            "url": "https://example.com",
        }

        upsert_restaurants([restaurant], self.db_path)

        restaurant["name"] = "Updated Name"
        restaurant["url"] = "https://updated.com"

        upsert_restaurants([restaurant], self.db_path)

        rows = self.connection.execute(
            "SELECT * FROM restaurants"
        ).fetchall()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "Updated Name")
        self.assertEqual(
            rows[0]["website_url"], "https://updated.com"
        )

    def test_upsert_preserves_existing_optional_metadata(self):
        restaurant = {
            "camis": "test_001",
            "name": "Test Restaurant",
            "url": "https://example.com",
            "borough": "Brooklyn",
            "cuisine": "Italian",
            "zip_code": "11201",
        }

        upsert_restaurants([restaurant], self.db_path)

        updated_restaurant = {
            "camis": "test_001",
            "name": "Updated Restaurant",
            "url": "https://example.com",
        }

        upsert_restaurants(
            [updated_restaurant], self.db_path
        )

        row = self.connection.execute(
            "SELECT * FROM restaurants WHERE camis = ?",
            ("test_001",),
        ).fetchone()

        self.assertEqual(row["name"], "Updated Restaurant")
        self.assertEqual(row["borough"], "Brooklyn")
        self.assertEqual(row["cuisine"], "Italian")
        self.assertEqual(row["zip_code"], "11201")

    def test_upsert_preserves_crawl_history(self):
        restaurant = {
            "camis": "test_001",
            "name": "Original Name",
            "url": "https://example.com",
        }

        upsert_restaurants([restaurant], self.db_path)

        self.insert_crawl("crawl_001")
        self.connection.commit()

        restaurant["name"] = "Updated Name"

        upsert_restaurants([restaurant], self.db_path)

        row = self.connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM crawl_runs
            WHERE camis = ?
            """,
            ("test_001",),
        ).fetchone()

        self.assertEqual(row["total"], 1)


if __name__ == "__main__":
    unittest.main()
