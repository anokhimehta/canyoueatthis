
"""SQLite storage for restaurant pipeline data."""

import sqlite3
from pathlib import Path

import config


SCHEMA = """
CREATE TABLE IF NOT EXISTS restaurants (
    camis TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    website_url TEXT,
    borough TEXT,
    cuisine TEXT,
    zip_code TEXT
);

CREATE TABLE IF NOT EXISTS crawl_runs (
    crawl_id TEXT PRIMARY KEY,
    camis TEXT NOT NULL,
    run_id TEXT NOT NULL,
    website_url TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    outcome TEXT NOT NULL,
    menu_discovery_status TEXT,
    metadata_json TEXT,
    FOREIGN KEY (camis) REFERENCES restaurants(camis)
);

CREATE TABLE IF NOT EXISTS pages (
    page_id TEXT PRIMARY KEY,
    crawl_id TEXT NOT NULL,
    url TEXT NOT NULL,
    status TEXT NOT NULL,
    file_path TEXT,
    discovery_method TEXT,
    depth INTEGER,
    FOREIGN KEY (crawl_id) REFERENCES crawl_runs(crawl_id)
);

CREATE TABLE IF NOT EXISTS extraction_runs (
    extraction_id TEXT PRIMARY KEY,
    crawl_id TEXT NOT NULL,
    detector_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    result_json TEXT,
    FOREIGN KEY (crawl_id) REFERENCES crawl_runs(crawl_id)
);

CREATE TABLE IF NOT EXISTS signals (
    signal_id TEXT PRIMARY KEY,
    extraction_id TEXT NOT NULL,
    page_id TEXT NOT NULL,
    signal_group TEXT NOT NULL,
    pattern TEXT NOT NULL,
    match_count INTEGER NOT NULL CHECK (match_count > 0),
    FOREIGN KEY (extraction_id)
        REFERENCES extraction_runs(extraction_id),
    FOREIGN KEY (page_id) REFERENCES pages(page_id),
    UNIQUE (extraction_id, page_id, signal_group, pattern)
);

CREATE INDEX IF NOT EXISTS idx_crawl_restaurant_run
ON crawl_runs(camis, run_id);

CREATE INDEX IF NOT EXISTS idx_pages_crawl
ON pages(crawl_id);

CREATE INDEX IF NOT EXISTS idx_extraction_crawl
ON extraction_runs(crawl_id);

CREATE INDEX IF NOT EXISTS idx_signals_extraction
ON signals(extraction_id);
"""


def connect(db_path: Path = config.DATABASE_PATH):
    """Open a database connection with foreign keys enabled."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize_database(
    db_path: Path = config.DATABASE_PATH,
) -> None:
    """Create the database and tables if they do not exist."""
    connection = connect(db_path)

    try:
        with connection:
            connection.executescript(SCHEMA)
    finally:
        connection.close()


def upsert_restaurants(
    restaurants: list,
    db_path: Path = config.DATABASE_PATH,
) -> None:
    """Insert restaurants or update existing restaurant metadata."""

    connection = connect(db_path)

    try:
        with connection:
            connection.executemany(
                """
                INSERT INTO restaurants (
                    camis,
                    name,
                    website_url,
                    borough,
                    cuisine,
                    zip_code
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(camis) DO UPDATE SET
                    name = excluded.name,
                    website_url = excluded.website_url,
                    borough = COALESCE(
                        excluded.borough, restaurants.borough
                    ),
                    cuisine = COALESCE(
                        excluded.cuisine, restaurants.cuisine
                    ),
                    zip_code = COALESCE(
                        excluded.zip_code, restaurants.zip_code
                    )
                """,
                [
                    (
                        restaurant["camis"],
                        restaurant["name"],
                        restaurant.get("url"),
                        restaurant.get("borough") or None,
                        restaurant.get("cuisine") or None,
                        restaurant.get("zip_code") or None,
                    )
                    for restaurant in restaurants
                ],
            )
    finally:
        connection.close()

if __name__ == "__main__":
    initialize_database()
    print(f"Database initialized: {config.DATABASE_PATH}")
