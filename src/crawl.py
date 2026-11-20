"""Crawl one restaurant's website: the homepage plus any menu pages it links to.

Saved files:  data/raw/<camis>/page_0.html (homepage), page_1.html, ...
Result record: data/outcomes/<camis>.json
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import config
from fetch import fetch_page
from find_links import find_menu_links


def _extension(content_type: str) -> str:
    content_type = (content_type or "").lower()
    if "pdf" in content_type:
        return ".pdf"
    if "html" in content_type or not content_type:
        return ".html"
    return ".bin"


def _fetch_and_save(url: str, folder: Path, index: int, fetch_fn) -> dict:
    """Fetch one page, save it as page_<index>.<ext>, and describe what happened."""
    result = fetch_fn(url)
    page = {"url": url, "status": result["status"], "file": None}
    if result["content"] is not None:
        filename = f"page_{index}{_extension(result['content_type'])}"
        (folder / filename).write_bytes(result["content"])
        page["file"] = filename
    return page


def crawl_site(
    camis: str,
    name: str,
    url: str,
    *,
    fetch_fn=fetch_page,
    delay: float = config.DELAY_SECONDS,
    raw_dir: Path = config.RAW_DIR,
    outcomes_dir: Path = config.OUTCOMES_DIR,
) -> dict:
    """Crawl one restaurant and return (and save) a record of what happened.

    outcome is the homepage status ("ok", "http_404", "blocked_by_robots", ...)
    or "no_website" when there is no URL to crawl.
    """
    outcomes_dir.mkdir(parents=True, exist_ok=True)
    pages = []
    platforms = []

    if not url:
        outcome = "no_website"
    else:
        folder = raw_dir / camis
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("page_*"):  # clear files from an earlier crawl
            try:
                old.unlink()
            except OSError:
                pass

        homepage = _fetch_and_save(url, folder, 0, fetch_fn)
        pages.append(homepage)
        time.sleep(delay)
        outcome = homepage["status"]

        if homepage["status"] == "ok" and homepage["file"].endswith(".html"):
            menu_links, platforms = find_menu_links(folder / homepage["file"], url)
            for index, link in enumerate(menu_links, start=1):
                pages.append(_fetch_and_save(link, folder, index, fetch_fn))
                time.sleep(delay)

    record = {
        "camis": camis,
        "name": name,
        "url": url,
        "outcome": outcome,
        "pages": pages,
        "platforms": platforms,
        "crawled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (outcomes_dir / f"{camis}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def crawl_batch(
    restaurants,
    *,
    force: bool = False,
    outcomes_dir: Path = config.OUTCOMES_DIR,
    **crawl_kwargs,
):
    """Crawl a list of {"camis", "name", "url"} dicts, one at a time.

    Yields (restaurant, record). The record is None when the restaurant already has
    results and force is False, which makes a stopped batch safe to restart.
    """
    for restaurant in restaurants:
        already_done = (outcomes_dir / f"{restaurant['camis']}.json").exists()
        if already_done and not force:
            yield restaurant, None
            continue
        record = crawl_site(
            restaurant["camis"],
            restaurant["name"],
            restaurant["url"],
            outcomes_dir=outcomes_dir,
            **crawl_kwargs,
        )
        yield restaurant, record
