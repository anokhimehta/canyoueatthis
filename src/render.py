"""Fetch pages with a real (headless) browser so menus built by JavaScript are visible.

RenderedFetcher returns the same dict as fetch.fetch_page, so it can be passed to
crawl_site / crawl_batch as fetch_fn. The browser starts on the first page and is
reused for the rest. Playwright is imported only when a page is rendered, so the rest
of the pipeline works without it installed.
"""
import atexit
import html as html_lib
import importlib.util
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup

import config
from crawl import crawl_site
from fetch import allowed_by_robots, fetch_page


def _result(status, content_type=None, content=None) -> dict:
    return {"status": status, "content_type": content_type, "content": content}


def _remove_consent_banners(page) -> None:
    selectors = json.dumps(config.CONSENT_BANNER_SELECTORS)
    page.evaluate(f"{selectors}.forEach(s => document.querySelectorAll(s).forEach(e => e.remove()))")


def _click_through_tabs(page) -> str:
    """Click each in-page tab (Dinner, Lunch, ...) and return the text each one reveals.

    Many menus show one tab at a time and unload the others, so we read each panel right
    after opening it. Returns HTML sections to append to the page, one per tab.
    """
    sections = []
    tabs = page.locator('[role="tab"]')
    for i in range(min(tabs.count(), config.RENDER_MAX_TABS)):
        try:
            tab = tabs.nth(i)
            label = tab.inner_text().strip()
            panel_id = tab.get_attribute("aria-controls")
            tab.click(timeout=3000)
            page.wait_for_timeout(config.RENDER_TAB_PAUSE_MS)
            if not panel_id:
                continue
            panel_html = page.locator(f'[id="{panel_id}"]').inner_html()
        except Exception:
            continue  # one stubborn tab should not lose the others
        sections.append(f'<section data-tab="{html_lib.escape(label)}">{panel_html}</section>')
    return "\n".join(sections)


class RenderedFetcher:
    def __init__(self, settle_ms: int = config.RENDER_SETTLE_MS):
        self.settle_ms = settle_ms
        self._playwright = None
        self._browser = None
        self._context = None
        atexit.register(self.close)  # the browser closes even if a batch is stopped

    @staticmethod
    def available() -> bool:
        """True when Playwright is installed (the browser itself is checked on first use)."""
        return importlib.util.find_spec("playwright") is not None

    def _start(self) -> None:
        from playwright.sync_api import sync_playwright  # imported late on purpose

        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(headless=True)
        self._context = self._browser.new_context(user_agent=config.USER_AGENT)

    def close(self) -> None:
        for thing in (self._context, self._browser):
            try:
                if thing:
                    thing.close()
            except Exception:
                pass
        try:
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass
        self._context = self._browser = self._playwright = None

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()

    def __call__(self, url: str) -> dict:
        # A browser tries to download a PDF instead of showing it, so use the plain fetcher
        if urlparse(url).path.lower().endswith(".pdf"):
            return fetch_page(url)
        if not allowed_by_robots(url):
            return _result("blocked_by_robots")

        if self._context is None:
            self._start()
        page = self._context.new_page()
        try:
            response = page.goto(url, wait_until="load", timeout=config.RENDER_TIMEOUT_MS)
            if response is None:
                return _result("site_broken")
            if response.status != 200:
                return _result(f"http_{response.status}")
            try:
                # Wait for scripts to finish loading dishes. Some sites never go quiet
                # (analytics keep running), so a timeout here is fine
                page.wait_for_load_state("networkidle", timeout=config.RENDER_IDLE_TIMEOUT_MS)
            except Exception:
                pass
            page.wait_for_timeout(self.settle_ms)
            _remove_consent_banners(page)
            html = page.content() + "\n" + _click_through_tabs(page)
        except Exception:
            return _result("site_broken")
        finally:
            page.close()
        return _result("ok", "text/html; charset=utf-8", html.encode("utf-8"))



# ---------------------------------------------------------------------------
# Automatic rendering: crawl normally, then use the browser only where needed
# ---------------------------------------------------------------------------

def _read_page(html_path):
    """Return (soup without consent banners, number of scripts)."""
    soup = BeautifulSoup(Path(html_path).read_bytes(), "html.parser")
    scripts = len(soup.find_all("script"))
    for selector in config.CONSENT_BANNER_SELECTORS:
        for banner in soup.select(selector):
            banner.decompose()
    return soup, scripts


def _readable_chars(soup) -> int:
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return len(soup.get_text(" ", strip=True))


def render_reasons(html_path, check_thin: bool = True) -> list:
    """Why a saved page probably needs a browser. An empty list means it reads fine as is.

    empty_tab_panels:       tabs (Dinner, Lunch, ...) whose dishes are not in the page yet
    thin_page_with_scripts: almost no readable text, but several scripts to build it.
                            Skipped when check_thin is False.
    """
    soup, scripts = _read_page(html_path)

    reasons = []
    for tab in soup.select('[role="tab"]'):
        panel_id = tab.get("aria-controls")
        if not panel_id:
            continue  # this tab does not say which panel it opens, so we cannot judge it
        panel = soup.find(id=panel_id)
        if panel is None or len(panel.get_text(strip=True)) < config.RENDER_EMPTY_PANEL_CHARS:
            reasons.append("empty_tab_panels")
            break

    if (check_thin and _readable_chars(soup) < config.RENDER_THIN_TEXT_CHARS
            and scripts >= config.RENDER_THIN_MIN_SCRIPTS):
        reasons.append("thin_page_with_scripts")
    return reasons


def _saved_pages(record: dict, folder: Path) -> list:
    return [(page, folder / page["file"]) for page in record["pages"] if page.get("file")]


def _html_text_total(record: dict, folder: Path) -> int:
    """Readable characters across all saved HTML pages."""
    return sum(_readable_chars(_read_page(path)[0])
               for page, path in _saved_pages(record, folder) if path.suffix == ".html")


def _has_menu_text_elsewhere(record: dict, folder: Path) -> bool:
    """True when the plain crawl already has plenty to read, so a thin page is not a problem.

    A thin page is often just a doorway to PDF menus or other pages that read fine.
    """
    if any(path.suffix == ".pdf" for _page, path in _saved_pages(record, folder)):
        return True
    return _html_text_total(record, folder) >= config.RENDER_ENOUGH_TEXT_CHARS


def _write_render_info(record: dict, outcomes_dir: Path, info: dict) -> dict:
    record["render"] = info
    (Path(outcomes_dir) / f"{record['camis']}.json").write_text(
        json.dumps(record, indent=2), encoding="utf-8")
    return record


def crawl_site_auto(camis, name, url, *, render_fn, mode="auto", **crawl_kwargs) -> dict:
    """crawl_site with browser rendering added.

    mode "never":  plain crawl only.
    mode "always": every page loads in the browser.
    mode "auto":   plain crawl first. If any saved page looks like an empty shell, crawl the
                   restaurant again in the browser and keep that version if it worked.
    The record gets a "render" entry saying what was needed and what happened.
    """
    if mode == "never":
        return crawl_site(camis, name, url, **crawl_kwargs)

    outcomes_dir = crawl_kwargs.get("outcomes_dir", config.OUTCOMES_DIR)
    folder = Path(crawl_kwargs.get("raw_dir", config.RAW_DIR)) / camis

    if mode == "always":
        record = crawl_site(camis, name, url, **{**crawl_kwargs, "fetch_fn": render_fn})
        return _write_render_info(record, outcomes_dir, {
            "mode": mode, "needed": None, "used": True, "helped": None, "reasons": {},
            "error": None})

    record = crawl_site(camis, name, url, **crawl_kwargs)
    check_thin = not _has_menu_text_elsewhere(record, folder)
    reasons = {}
    for page, path in _saved_pages(record, folder):
        if path.suffix == ".html":
            found = render_reasons(path, check_thin=check_thin)
            if found:
                reasons[page["file"]] = found
    text_before = _html_text_total(record, folder)
    info = {"mode": mode, "needed": bool(reasons), "used": False, "helped": None,
            "reasons": reasons, "error": None}

    if reasons:
        can_render = getattr(render_fn, "available", lambda: True)()
        if not can_render:
            info["error"] = "playwright is not installed"
        else:
            rendered = None
            try:
                rendered = crawl_site(camis, name, url, **{**crawl_kwargs, "fetch_fn": render_fn})
            except Exception as exc:
                info["error"] = f"{type(exc).__name__}: {exc}"
            if rendered is not None and rendered["outcome"] == "ok":
                record, info["used"] = rendered, True
                text_after = _html_text_total(rendered, folder)
                info["helped"] = (text_after >= text_before + config.RENDER_MIN_GAIN_CHARS
                                  and text_after >= text_before * config.RENDER_MIN_GAIN_RATIO)
            else:
                if rendered is not None:
                    info["error"] = f"browser crawl ended with {rendered['outcome']}"
                # the browser attempt replaced the saved pages, so put the plain ones back
                record = crawl_site(camis, name, url, **crawl_kwargs)
    return _write_render_info(record, outcomes_dir, info)


def crawl_site_isolated(
    camis,
    name,
    url,
    *,
    mode="auto",
    **crawl_kwargs,
) -> dict:
    """Crawl with an isolated browser fetcher."""

    with RenderedFetcher() as render_fn:
        return crawl_site_auto(
            camis,
            name,
            url,
            render_fn=render_fn,
            mode=mode,
            **crawl_kwargs,
        )
    
def render_summary(outcomes_dir=config.OUTCOMES_DIR) -> dict:
    """Summarize browser usage across saved crawl attempts."""
    total = needed = used = helped = 0
    reasons = Counter()
    for path in sorted(Path(outcomes_dir).rglob("*.json")):
        info = json.loads(path.read_text(encoding="utf-8")).get("render")
        if not info:
            continue  # crawled before automatic rendering existed
        total += 1
        needed += bool(info.get("needed"))
        used += bool(info.get("used"))
        helped += bool(info.get("helped"))
        reasons.update({r for found in info.get("reasons", {}).values() for r in found})
    return {"restaurants": total, "needed_browser": needed, "browser_used": used,
            "browser_helped": helped, "reasons": dict(reasons)}
