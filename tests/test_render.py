"""Checks for the headless-browser fetcher, using a fake browser (no Playwright or internet needed).

Run from the project folder:
    python -m unittest discover -s tests -v
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import render  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class FakeResponse:
    def __init__(self, status):
        self.status = status


class FakeTab:
    def __init__(self, label, panel_html, click_error=None):
        self.label, self.panel_html, self.click_error = label, panel_html, click_error

    def inner_text(self):
        return self.label

    def get_attribute(self, name):
        return "panel-" + self.label

    def click(self, timeout):
        if self.click_error:
            raise self.click_error

    def inner_html(self):
        return self.panel_html


class FakeLocator:
    def __init__(self, items):
        self.items = items

    def count(self):
        return len(self.items)

    def nth(self, i):
        return self.items[i]


class FakePage:
    def __init__(self, html="<html><body>Dinner menu</body></html>", status=200,
                 goto_error=None, idle_error=None, tabs=()):
        self.html, self.status = html, status
        self.tabs = list(tabs)
        self.scripts = []
        self.goto_error, self.idle_error = goto_error, idle_error
        self.closed = False

    def goto(self, url, wait_until, timeout):
        if self.goto_error:
            raise self.goto_error
        return FakeResponse(self.status) if self.status is not None else None

    def wait_for_load_state(self, state, timeout):
        if self.idle_error:
            raise self.idle_error

    def wait_for_timeout(self, ms):
        pass

    def evaluate(self, script):
        self.scripts.append(script)

    def locator(self, selector):
        if selector == '[role="tab"]':
            return FakeLocator(self.tabs)
        # a panel lookup: [id="panel-<label>"]
        label = selector.split("panel-")[1].rstrip('"]')
        return next(t for t in self.tabs if t.label == label)

    def content(self):
        return self.html

    def close(self):
        self.closed = True


class FakeContext:
    def __init__(self, page):
        self.page = page

    def new_page(self):
        return self.page


def fetcher_with(page):
    fetcher = render.RenderedFetcher(settle_ms=0)
    fetcher._context = FakeContext(page)  # skips starting a real browser
    return fetcher


@mock.patch.object(render, "allowed_by_robots", return_value=True)
class RenderedFetcherTests(unittest.TestCase):
    def test_rendered_html_is_returned_as_bytes(self, _robots):
        page = FakePage(html="<html><body>Dishes loaded by JS</body></html>")
        result = fetcher_with(page)("https://example.com/")
        self.assertEqual(result["status"], "ok")
        self.assertIn(b"Dishes loaded by JS", result["content"])
        self.assertIn("html", result["content_type"])
        self.assertTrue(page.closed)

    def test_each_tab_is_clicked_and_its_dishes_are_added(self, _robots):
        page = FakePage(tabs=[
            FakeTab("DINNER", "<p>Burrata, contains dairy</p>"),
            FakeTab("LUNCH", "<p>Chicken parm</p>"),
        ])
        html = fetcher_with(page)("https://example.com/")["content"].decode()
        self.assertIn('data-tab="DINNER"', html)
        self.assertIn("Burrata, contains dairy", html)
        self.assertIn("Chicken parm", html)

    def test_a_tab_that_cannot_be_clicked_is_skipped(self, _robots):
        page = FakePage(tabs=[
            FakeTab("DINNER", "<p>Burrata</p>", click_error=RuntimeError("hidden")),
            FakeTab("LUNCH", "<p>Chicken parm</p>"),
        ])
        html = fetcher_with(page)("https://example.com/")["content"].decode()
        self.assertNotIn("Burrata", html)
        self.assertIn("Chicken parm", html)

    def test_cookie_banners_are_removed_before_reading(self, _robots):
        page = FakePage()
        fetcher_with(page)("https://example.com/")
        self.assertTrue(any("CybotCookiebotDialog" in s for s in page.scripts))

    def test_a_site_that_never_goes_quiet_still_returns_the_page(self, _robots):
        page = FakePage(idle_error=TimeoutError("networkidle"))
        self.assertEqual(fetcher_with(page)("https://example.com/")["status"], "ok")

    def test_http_error_is_reported_with_its_code(self, _robots):
        result = fetcher_with(FakePage(status=404))("https://example.com/")
        self.assertEqual(result["status"], "http_404")
        self.assertIsNone(result["content"])

    def test_load_failure_is_site_broken_and_page_is_closed(self, _robots):
        page = FakePage(goto_error=RuntimeError("net::ERR_NAME_NOT_RESOLVED"))
        result = fetcher_with(page)("https://example.com/")
        self.assertEqual(result["status"], "site_broken")
        self.assertTrue(page.closed)

    def test_no_response_is_site_broken(self, _robots):
        self.assertEqual(fetcher_with(FakePage(status=None))("https://example.com/")["status"],
                         "site_broken")

    def test_pdf_goes_to_the_plain_fetcher(self, _robots):
        page = FakePage()
        plain = {"status": "ok", "content_type": "application/pdf", "content": b"%PDF"}
        with mock.patch.object(render, "fetch_page", return_value=plain) as plain_fetch:
            result = fetcher_with(page)("https://example.com/menu.PDF")
        self.assertEqual(result, plain)
        plain_fetch.assert_called_once()
        self.assertFalse(page.closed)  # the browser was never used


class RobotsTests(unittest.TestCase):
    def test_blocked_site_never_opens_a_page(self):
        page = FakePage()
        with mock.patch.object(render, "allowed_by_robots", return_value=False):
            result = fetcher_with(page)("https://example.com/")
        self.assertEqual(result["status"], "blocked_by_robots")
        self.assertFalse(page.closed)


# ---------------------------------------------------------------------------
# Automatic rendering
# ---------------------------------------------------------------------------

FILLER = "<p>" + "Welcome to our restaurant in New York. " * 20 + "</p>"
SCRIPTS = "<script></script>" * 4
COOKIE_BANNER = (
    '<div id="CybotCookiebotDialog"><button role="tab" aria-controls="c1">Consent</button>'
    "</div>"
)
TABS = (
    '<div role="tablist"><button role="tab" aria-controls="p-dinner">DINNER</button>'
    '<button role="tab" aria-controls="p-lunch">LUNCH</button></div>'
)
SHELL_PAGE = f"<html><body>{COOKIE_BANNER}{FILLER}{TABS}{SCRIPTS}</body></html>".encode()
FULL_PAGE = (
    f"<html><body>{FILLER}{TABS}"
    f'<div id="p-dinner">{"Burrata with basil and olive oil. " * 3}</div>'
    f'<div id="p-lunch">{"Chicken parm with fresh mozzarella. " * 3}</div>'
    f"</body></html>"
).encode()


def page_fetcher(html, status="ok"):
    calls = []

    def fetch(url):
        calls.append(url)
        content = html if status == "ok" else None
        return {"status": status, "content_type": "text/html", "content": content}

    fetch.calls = calls
    return fetch


def routed_fetcher(routes):
    """Fetcher that answers each URL with its own (content type, bytes)."""
    def fetch(url):
        if url not in routes:
            return {"status": "http_404", "content_type": None, "content": None}
        content_type, content = routes[url]
        return {"status": "ok", "content_type": content_type, "content": content}
    return fetch


THIN_PAGE = f'<html><body><div id="root"></div>{SCRIPTS}</body></html>'.encode()
THIN_PAGE_WITH_PDF_LINK = (
    f'<html><body><a href="/menu.pdf">Menu</a>{SCRIPTS}</body></html>'.encode())


class FakeRenderer:
    """Stands in for RenderedFetcher: fetches like the plain fetcher but counts the calls."""

    def __init__(self, html, installed=True, error=None, status="ok"):
        self._fetch = page_fetcher(html, status)
        self.installed, self.error = installed, error
        self.calls = self._fetch.calls

    def available(self):
        return self.installed

    def __call__(self, url):
        if self.error:
            raise self.error
        return self._fetch(url)


class RenderReasonsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def reasons(self, html):
        path = self.tmp / "page.html"
        path.write_bytes(html if isinstance(html, bytes) else html.encode())
        return render.render_reasons(path)

    def test_tabs_without_dishes_need_a_browser(self):
        self.assertEqual(self.reasons(SHELL_PAGE), ["empty_tab_panels"])

    def test_tabs_whose_dishes_are_present_are_fine(self):
        self.assertEqual(self.reasons(FULL_PAGE), [])

    def test_cookie_banner_tabs_are_ignored(self):
        page = f"<html><body>{COOKIE_BANNER}{FILLER}{SCRIPTS}</body></html>"
        self.assertEqual(self.reasons(page), [])

    def test_tabs_that_name_no_panel_are_not_judged(self):
        page = (f'<html><body>{FILLER}<button role="tab">DINNER</button>'
                f'<button role="tab">LUNCH</button>{SCRIPTS}</body></html>')
        self.assertEqual(self.reasons(page), [])

    def test_a_page_with_almost_no_text_but_scripts_needs_a_browser(self):
        page = f'<html><body><div id="root"></div>{SCRIPTS}</body></html>'
        self.assertEqual(self.reasons(page), ["thin_page_with_scripts"])

    def test_a_short_static_page_without_scripts_is_fine(self):
        self.assertEqual(self.reasons("<html><body><p>Open daily 5pm</p></body></html>"), [])

    def test_real_saved_pages_need_no_browser(self):
        for name in ("missada_home.html", "smor_home.html", "smor_east_village_menu.html"):
            with self.subTest(page=name):
                self.assertEqual(render.render_reasons(FIXTURES / name), [])


class AutoRenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.kw = dict(raw_dir=self.tmp / "raw", outcomes_dir=self.tmp / "out", delay=0)

    def crawl(self, static_html, renderer, mode="auto"):
        return render.crawl_site_auto(
            "r1", "Test", "https://example.com/", render_fn=renderer, mode=mode,
            fetch_fn=page_fetcher(static_html), **self.kw)

    def saved_text(self):
        return (self.tmp / "raw" / "r1" / "page_0.html").read_text()

    def saved_record(self):
        return json.loads((self.tmp / "out" / "r1.json").read_text())

    def test_a_shell_page_is_crawled_again_in_the_browser(self):
        renderer = FakeRenderer(FULL_PAGE)
        record = self.crawl(SHELL_PAGE, renderer)
        self.assertTrue(record["render"]["needed"])
        self.assertTrue(record["render"]["used"])
        self.assertEqual(list(record["render"]["reasons"]), ["page_0.html"])
        self.assertIn("Burrata", self.saved_text())
        self.assertEqual(self.saved_record()["render"]["used"], True)

    def test_a_readable_page_never_starts_the_browser(self):
        renderer = FakeRenderer(FULL_PAGE)
        record = self.crawl(FULL_PAGE, renderer)
        self.assertEqual(renderer.calls, [])
        self.assertFalse(record["render"]["needed"])
        self.assertFalse(record["render"]["used"])

    def test_missing_playwright_keeps_the_plain_pages_and_says_why(self):
        renderer = FakeRenderer(FULL_PAGE, installed=False)
        record = self.crawl(SHELL_PAGE, renderer)
        self.assertTrue(record["render"]["needed"])
        self.assertFalse(record["render"]["used"])
        self.assertIn("not installed", record["render"]["error"])
        self.assertEqual(renderer.calls, [])
        self.assertNotIn("Burrata", self.saved_text())

    def test_a_browser_crash_puts_the_plain_pages_back(self):
        renderer = FakeRenderer(FULL_PAGE, error=RuntimeError("browser missing"))
        record = self.crawl(SHELL_PAGE, renderer)
        self.assertFalse(record["render"]["used"])
        self.assertIn("browser missing", record["render"]["error"])
        self.assertEqual(record["outcome"], "ok")
        self.assertTrue((self.tmp / "raw" / "r1" / "page_0.html").exists())

    def test_a_failed_browser_crawl_puts_the_plain_pages_back(self):
        renderer = FakeRenderer(FULL_PAGE, status="http_500")
        record = self.crawl(SHELL_PAGE, renderer)
        self.assertFalse(record["render"]["used"])
        self.assertEqual(record["outcome"], "ok")
        self.assertTrue((self.tmp / "raw" / "r1" / "page_0.html").exists())

    def test_never_mode_leaves_no_render_entry(self):
        record = self.crawl(SHELL_PAGE, FakeRenderer(FULL_PAGE), mode="never")
        self.assertNotIn("render", record)

    def test_always_mode_uses_the_browser_without_checking(self):
        static = page_fetcher(FULL_PAGE)
        renderer = FakeRenderer(FULL_PAGE)
        kw = {**self.kw, "fetch_fn": static}
        record = render.crawl_site_auto(
            "r1", "Test", "https://example.com/", render_fn=renderer, mode="always", **kw)
        self.assertEqual(static.calls, [])
        self.assertTrue(record["render"]["used"])

    def test_a_thin_page_that_links_to_a_pdf_menu_is_not_a_problem(self):
        static = routed_fetcher({
            "https://example.com/": ("text/html", THIN_PAGE_WITH_PDF_LINK),
            "https://example.com/menu.pdf": ("application/pdf", b"%PDF-1.4 fake"),
        })
        renderer = FakeRenderer(FULL_PAGE)
        record = render.crawl_site_auto(
            "r1", "Test", "https://example.com/", render_fn=renderer, fetch_fn=static, **self.kw)
        self.assertEqual(renderer.calls, [])
        self.assertFalse(record["render"]["needed"])

    def test_a_thin_page_is_ignored_when_other_pages_have_plenty_of_text(self):
        long_page = f"<html><body>{'Dishes and prices. ' * 250}{SCRIPTS}</body></html>".encode()
        static = routed_fetcher({
            "https://example.com/": ("text/html",
                                     f'<html><body><a href="/menu">Menu</a>{SCRIPTS}</body></html>'.encode()),
            "https://example.com/menu": ("text/html", long_page),
        })
        renderer = FakeRenderer(FULL_PAGE)
        record = render.crawl_site_auto(
            "r1", "Test", "https://example.com/", render_fn=renderer, fetch_fn=static, **self.kw)
        self.assertEqual(renderer.calls, [])
        self.assertFalse(record["render"]["needed"])

    def test_a_thin_page_with_nothing_else_still_needs_the_browser(self):
        renderer = FakeRenderer(FULL_PAGE)
        record = self.crawl(THIN_PAGE, renderer)
        self.assertTrue(record["render"]["needed"])
        self.assertTrue(record["render"]["used"])

    def test_browser_is_marked_helpful_when_it_finds_much_more_text(self):
        record = self.crawl(THIN_PAGE, FakeRenderer(FULL_PAGE))
        self.assertTrue(record["render"]["helped"])

    def test_browser_is_marked_not_helpful_when_the_page_is_no_fuller(self):
        record = self.crawl(SHELL_PAGE, FakeRenderer(SHELL_PAGE))
        self.assertTrue(record["render"]["used"])
        self.assertFalse(record["render"]["helped"])

    def test_empty_tabs_still_trigger_even_when_there_is_other_text(self):
        long_page = (f"<html><body>{'Dishes and prices. ' * 250}{TABS}</body></html>").encode()
        record = self.crawl(long_page, FakeRenderer(FULL_PAGE))
        self.assertTrue(record["render"]["needed"])

    def test_summary_counts_restaurants_that_needed_a_browser(self):
        out = self.tmp / "out"
        out.mkdir(parents=True)
        entries = {
            "a": {"render": {"needed": True, "used": True, "helped": True,
                             "reasons": {"page_0.html": ["empty_tab_panels"]}}},
            "b": {"render": {"needed": False, "used": False, "reasons": {}}},
            "c": {},  # crawled before automatic rendering existed
        }
        for name, record in entries.items():
            (out / f"{name}.json").write_text(json.dumps(record))
        self.assertEqual(render.render_summary(out), {
            "restaurants": 2, "needed_browser": 1, "browser_used": 1, "browser_helped": 1,
            "reasons": {"empty_tab_panels": 1}})


if __name__ == "__main__":
    unittest.main()
