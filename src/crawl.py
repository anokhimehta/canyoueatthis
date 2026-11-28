import json
import time
from datetime import datetime, timezone
from pathlib import Path

import config
from fetch import fetch_page
from urllib.parse import urlsplit, urlunsplit
from find_links import find_page_links, section_menu_urls
from concurrent.futures import ThreadPoolExecutor, as_completed

from threading import Lock

from database import (
    start_crawl,
    complete_crawl,
    fail_crawl,
    has_completed_crawl,
)

def _extension(content_type: str) -> str:
    content_type = (content_type or "").lower()
    if "pdf" in content_type:
        return ".pdf"
    if "html" in content_type or not content_type:
        return ".html"
    return ".bin"

def _normalize_url(url: str) -> str:
    """Normalize a URL so duplicate links can be recognized."""
    parts = urlsplit(url)

    scheme = parts.scheme.lower()
    hostname = (parts.hostname or "").lower()

    # Treat www.example.com and example.com as the same host.
    if hostname.startswith("www."):
        hostname = hostname[4:]

    # Remove default ports.
    port = parts.port
    netloc = hostname
    if port and not (
        (scheme == "https" and port == 443)
        or (scheme == "http" and port == 80)
    ):
        netloc = f"{hostname}:{port}"

    path = parts.path.rstrip("/") or "/"

    # Fragments do not identify separate pages.
    return urlunsplit((scheme, netloc, path, parts.query, ""))

def _fetch_and_save(url: str, folder: Path, index: int, fetch_fn) -> dict:
    """Fetch one page, save its bytes if present, and describe the result."""
    result = fetch_fn(url)
    page = {"url": url, "status": result["status"], "file": None}
    if result["content"] is not None:
        filename = f"page_{index}{_extension(result['content_type'])}"
        (folder / filename).write_bytes(result["content"])
        page["file"] = filename
    return page


def _budget_used_up(pages) -> bool:
    """True when the crawl has saved enough pages, or has tried too many addresses.

    Only saved pages count toward MAX_LINKED_PAGES. A guessed address that returns
    "not found" costs a request but should not use up a page slot.
    """
    followed = pages[1:]  # the homepage is not counted
    saved = sum(1 for page in followed if page.get("file"))
    return saved >= config.MAX_LINKED_PAGES or len(followed) >= config.MAX_ADDRESSES_TRIED


def _is_section_page(url: str) -> bool:
    """True for a section page such as /restaurant or /bakery, judged by its path only.

    The host name is ignored (hangawirestaurant.com is not a restaurant section), and so
    is a menu page inside a section (/bakery/menu).
    """
    parts = [part for part in urlsplit(url).path.lower().split("/") if part]
    return bool(parts) and parts[-1] in config.SECTION_WORDS


def _follow_menu_links(homepage_url, homepage_file, pages, folder, fetch_fn, delay) -> list:
    """Discover direct menus, section pages, then bounded common menu paths."""
    platforms = set()
    visited = {_normalize_url(homepage_url)}
    to_expand = [(homepage_url, homepage_file, 0)]

    def fetch_candidate(url, depth, method):
        if _budget_used_up(pages):
            return None
        normalized = _normalize_url(url)
        if normalized in visited:
            return None
        visited.add(normalized)
        page = _fetch_and_save(url, folder, len(pages), fetch_fn)
        page["depth"] = depth
        page["discovery_method"] = method
        pages.append(page)
        time.sleep(delay)
        return page

    while to_expand:
        page_url, page_file, depth = to_expand.pop(0)
        menu_links, section_links, found_platforms = find_page_links(page_file, page_url)
        platforms.update(found_platforms)

        # Direct menu links are the strongest candidates and are processed first.
        for link in menu_links:
            page = fetch_candidate(link, depth + 1, "homepage_link" if depth == 0 else "menu_page_link")
            if page and page["status"] == "ok" and page["file"] and page["file"].endswith(".html"):
                if depth + 1 < config.MAX_LINK_DEPTH:
                    to_expand.append((link, folder / page["file"], depth + 1))

        # Section links are useful hubs, but aren't automatically treated as menus.
        if depth + 1 < config.MAX_LINK_DEPTH:
            for link in section_links:
                page = fetch_candidate(link, depth + 1, "section_link")
                if page and page["status"] == "ok" and page["file"] and page["file"].endswith(".html"):
                    to_expand.append((link, folder / page["file"], depth + 1))

        # When a section page has no menu link in its HTML, try a short allowlist
        # of conventional child paths (e.g. /restaurant/dinner, /restaurant/brunch).
        if depth == 1 and _is_section_page(page_url):
            for candidate in section_menu_urls(page_url):
                page = fetch_candidate(candidate, depth + 1, "url_pattern")
                if page and page["status"] == "ok" and page["file"] and page["file"].endswith(".html"):
                    # Don't recursively pattern-probe discovered menu pages.
                    pass

        if _budget_used_up(pages):
            break

    return sorted(platforms)

def _get_menu_discovery_status(homepage, pages, platforms) -> str:
    """Determine whether menu candidates were successfully retrieved."""

    # The homepage must be accessible before we can discover its links.
    if homepage["status"] != "ok" or not homepage.get("file"):
        return "homepage_inaccessible"

    # These discovery methods represent URLs identified as menu candidates.
    menu_methods = {
        "homepage_link",
        "menu_page_link",
        "url_pattern",
    }

    candidates = [
        page for page in pages[1:]
        if page.get("discovery_method") in menu_methods
    ]

    retrieved = [
        page for page in candidates
        if page.get("status") == "ok" and page.get("file")
    ]

    if retrieved:
        return "menu_candidates_retrieved"

    if candidates:
        return "menu_links_unavailable"

    if platforms:
        return "external_platform_found"

    return "no_menu_links_found"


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
    """Crawl one restaurant and save a record of what happened."""
    outcomes_dir.mkdir(parents=True, exist_ok=True)
    pages = []
    platforms = []

    if not url:
        outcome = "no_website"
        menu_discovery_status = "no_website"
    else:
        folder = raw_dir / camis
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.iterdir():
            if old.is_file():
                old.unlink()

        homepage = _fetch_and_save(url, folder, 0, fetch_fn)
        homepage["depth"] = 0
        homepage["discovery_method"] = "restaurant_website"
        pages.append(homepage)
        time.sleep(delay)
        outcome = homepage["status"]

        if homepage["status"] == "ok" and homepage["file"] and homepage["file"].endswith(".html"):
            platforms = _follow_menu_links(url, folder / homepage["file"], pages, folder, fetch_fn, delay)

        menu_discovery_status = _get_menu_discovery_status(
            homepage, pages, platforms
        )
        
    record = {
        "camis": camis,
        "name": name,
        "url": url,
        "outcome": outcome,
        "menu_discovery_status": menu_discovery_status,
        "pages": pages,
        "platforms": platforms,
        "crawled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (outcomes_dir / f"{camis}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def crawl_with_persistence(
    restaurant: dict,
    *,
    crawl_fn=None,
    raw_dir: Path = config.RAW_DIR,
    outcomes_dir: Path = config.OUTCOMES_DIR,
    run_id: str = config.RUN_ID,
    db_path: Path = config.DATABASE_PATH,
    **crawl_kwargs,
) -> dict:
    """Execute and persist one logical crawl attempt."""

    crawl_id = start_crawl(
        restaurant,
        run_id=run_id,
        db_path=db_path,
    )

    attempt_raw_dir = Path(raw_dir) / crawl_id
    attempt_outcomes_dir = Path(outcomes_dir) / crawl_id

    try:
        record = (crawl_fn or crawl_site)(
            restaurant["camis"],
            restaurant["name"],
            restaurant["url"],
            raw_dir=attempt_raw_dir,
            outcomes_dir=attempt_outcomes_dir,
            **crawl_kwargs,
        )

        record["crawl_id"] = crawl_id
        record["run_id"] = run_id

        raw_folder = attempt_raw_dir / restaurant["camis"]

        # Include the identifiers in the saved outcome JSON.
        outcome_file = (
            attempt_outcomes_dir / f"{restaurant['camis']}.json"
        )
        outcome_file.write_text(
            json.dumps(record, indent=2),
            encoding="utf-8",
        )

        complete_crawl(
            crawl_id,
            record,
            raw_folder.resolve().relative_to(
                config.PROJECT_ROOT.resolve()
            ),
            db_path=db_path,
        )

    except Exception as error:
        fail_crawl(
            crawl_id,
            error,
            db_path=db_path,
        )
        raise

    return record

def crawl_batch(
    restaurants,
    *,
    force: bool = False,
    outcomes_dir: Path = config.OUTCOMES_DIR,
    crawl_fn=None,
    persist: bool = False,
    run_id: str = config.RUN_ID,
    db_path: Path = config.DATABASE_PATH,
    workers: int = 1,
    **crawl_kwargs,
):
    """Process restaurants sequentially or concurrently."""

    if workers < 1:
        raise ValueError("workers must be at least 1")

    options = {
        "force": force,
        "outcomes_dir": outcomes_dir,
        "crawl_fn": crawl_fn,
        "persist": persist,
        "run_id": run_id,
        "db_path": db_path,
        **crawl_kwargs,
    }

    def safe_crawl(restaurant):
        try:
            return _crawl_one(restaurant, **options)
        except Exception as error:
            return restaurant, {
                "outcome": "error",
                "error_type": type(error).__name__,
                "error_message": str(error),
                "pages": [],
                "platforms": [],
            }

    if workers == 1:
        for restaurant in restaurants:
            yield safe_crawl(restaurant)
        return

    restaurants = list(restaurants)

    domain_locks = {}

    for restaurant in restaurants:
        domain = _get_domain(restaurant["url"])

        if domain and domain not in domain_locks:
            domain_locks[domain] = Lock()

    def crawl_with_lock(restaurant):
        domain = _get_domain(restaurant["url"])

        if not domain:
            return safe_crawl(restaurant)

        with domain_locks[domain]:
            return safe_crawl(restaurant)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [
            executor.submit(crawl_with_lock, restaurant)
            for restaurant in restaurants
        ]

        for future in as_completed(futures):
            yield future.result()
            
def _get_domain(url: str) -> str:
    """Return a normalized hostname for crawl coordination."""

    hostname = (urlsplit(url).hostname or "").lower()

    if hostname.startswith("www."):
        hostname = hostname[4:]

    return hostname

def _crawl_one(
    restaurant: dict,
    *,
    force: bool = False,
    outcomes_dir: Path = config.OUTCOMES_DIR,
    crawl_fn=None,
    persist: bool = False,
    run_id: str = config.RUN_ID,
    db_path: Path = config.DATABASE_PATH,
    **crawl_kwargs,
) -> tuple:
    """Process one restaurant, skipping completed crawls."""

    camis = restaurant["camis"]

    if persist:
        already_done = has_completed_crawl(
            camis,
            run_id=run_id,
            db_path=db_path,
        )
    else:
        already_done = (
            Path(outcomes_dir) / f"{camis}.json"
        ).exists()

    if already_done and not force:
        return restaurant, None

    if persist:
        record = crawl_with_persistence(
            restaurant,
            crawl_fn=crawl_fn,
            outcomes_dir=outcomes_dir,
            run_id=run_id,
            db_path=db_path,
            **crawl_kwargs,
        )
    else:
        record = (crawl_fn or crawl_site)(
            camis,
            restaurant["name"],
            restaurant["url"],
            outcomes_dir=outcomes_dir,
            **crawl_kwargs,
        )

    return restaurant, record