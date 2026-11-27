
"""SQLite storage for restaurant pipeline data."""

import sqlite3
from pathlib import Path

import json
from datetime import datetime, timezone
from uuid import uuid4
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

def utc_now() -> str:
    """Return the current UTC timestamp."""
    return datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    )


def start_crawl(
    restaurant: dict,
    run_id: str = config.RUN_ID,
    db_path: Path = config.DATABASE_PATH,
) -> str:
    """Register a new crawl attempt and return its ID."""

    crawl_id = str(uuid4())
    connection = connect(db_path)

    try:
        with connection:
            connection.execute(
                """
                INSERT INTO crawl_runs (
                    crawl_id,
                    camis,
                    run_id,
                    website_url,
                    started_at,
                    outcome
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    crawl_id,
                    restaurant["camis"],
                    run_id,
                    restaurant.get("url"),
                    utc_now(),
                    "running",
                ),
            )
    finally:
        connection.close()

    return crawl_id

def complete_crawl(
    crawl_id: str,
    record: dict,
    raw_folder: Path,
    db_path: Path = config.DATABASE_PATH,
) -> None:
    """Save a crawl's final outcome and page records."""

    connection = connect(db_path)

    try:
        with connection:
            cursor = connection.execute(
                """
                UPDATE crawl_runs
                SET completed_at = ?,
                    outcome = ?,
                    menu_discovery_status = ?,
                    metadata_json = ?
                WHERE crawl_id = ?
                    AND outcome = 'running'
                """,
                (
                    utc_now(),
                    record["outcome"],
                    record.get("menu_discovery_status"),
                    json.dumps(record),
                    crawl_id,
                ),
            )

            if cursor.rowcount != 1:
                raise ValueError(
                    f"No running crawl found: {crawl_id}"
                )

            connection.executemany(
                """
                INSERT INTO pages (
                    page_id,
                    crawl_id,
                    url,
                    status,
                    file_path,
                    discovery_method,
                    depth
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        str(uuid4()),
                        crawl_id,
                        page["url"],
                        page["status"],
                        str(raw_folder / page["file"])
                        if page.get("file")
                        else None,
                        page.get("discovery_method"),
                        page.get("depth"),
                    )
                    for page in record["pages"]
                ],
            )
    finally:
        connection.close()

def fail_crawl(
    crawl_id: str,
    error: Exception,
    db_path: Path = config.DATABASE_PATH,
) -> None:
    """Record an unexpected crawl exception."""

    connection = connect(db_path)

    try:
        with connection:
            cursor = connection.execute(
                """
                UPDATE crawl_runs
                SET completed_at = ?,
                    outcome = ?,
                    metadata_json = ?
                WHERE crawl_id = ?
                    AND outcome = 'running'
                """,
                (
                    utc_now(),
                    "error",
                    json.dumps({
                        "error_type": type(error).__name__,
                        "error_message": str(error),
                    }),
                    crawl_id,
                ),
            )

            if cursor.rowcount != 1:
                raise ValueError(
                    f"No running crawl found: {crawl_id}"
                )
    finally:
        connection.close()

def has_completed_crawl(
    camis: str,
    run_id: str = config.RUN_ID,
    db_path: Path = config.DATABASE_PATH,
) -> bool:
    """Check whether a restaurant has a finished crawl in this run."""

    connection = connect(db_path)

    try:
        row = connection.execute(
            """
            SELECT 1
            FROM crawl_runs
            WHERE camis = ?
                AND run_id = ?
                AND completed_at IS NOT NULL
                AND outcome NOT IN ('running', 'error')
            LIMIT 1
            """,
            (camis, run_id),
        ).fetchone()

        return row is not None

    finally:
        connection.close()
        
if __name__ == "__main__":
    initialize_database()
    print(f"Database initialized: {config.DATABASE_PATH}")
