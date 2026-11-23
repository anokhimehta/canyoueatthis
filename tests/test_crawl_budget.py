"""Checks that guessed addresses do not waste the crawl's page budget.

Run from the project folder:
    python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import config  # noqa: E402
from crawl import _is_section_page  # noqa: E402
from test_pipeline import FakeWeb, TempDirTestCase, html_page, text_page  # noqa: E402

SITE = "https://example.com"


class SectionPageTests(unittest.TestCase):
    def test_a_section_page_is_recognized_by_its_path(self):
        self.assertTrue(_is_section_page("https://example.com/restaurant"))
        self.assertTrue(_is_section_page("https://example.com/bakery/"))

    def test_a_host_name_containing_a_section_word_does_not_count(self):
        self.assertFalse(_is_section_page("https://hangawirestaurant.com/menus/"))
        self.assertFalse(_is_section_page("https://hangawirestaurant.com/"))

    def test_a_menu_page_inside_a_section_is_not_a_section_page(self):
        self.assertFalse(_is_section_page("https://example.com/bakery/menu"))


class CrawlBudgetTests(TempDirTestCase):
    def test_guessed_addresses_that_404_do_not_use_up_page_slots(self):
        # Like Win Son: the bakery menu is crawled first, then the restaurant section
        home = html_page(("Menu", "/bakery/menu"), ("Restaurant", "/restaurant"))
        web = FakeWeb({
            f"{SITE}/": home,
            f"{SITE}/bakery/menu": text_page("Bakery menu: cake 8"),
            f"{SITE}/restaurant": text_page("Welcome. Dinner and brunch served."),
            f"{SITE}/restaurant/dinner": text_page("Dinner: noodles 18 (v)"),
            f"{SITE}/restaurant/brunch": text_page("Brunch: pancakes 16"),
        })
        with mock.patch.object(config, "MAX_LINKED_PAGES", 4):
            record = self.crawl("winson", "Win Son", f"{SITE}/", web)
        urls = [p["url"] for p in record["pages"] if p["file"]]
        self.assertIn(f"{SITE}/restaurant/dinner", urls)
        self.assertIn(f"{SITE}/restaurant/brunch", urls)

    def test_a_menu_page_inside_a_section_is_not_probed(self):
        web = FakeWeb({
            f"{SITE}/": html_page(("Menu", "/bakery/menu")),
            f"{SITE}/bakery/menu": text_page("Bakery menu: cake 8"),
        })
        self.crawl("bakery", "Bakery", f"{SITE}/", web)
        self.assertNotIn(f"{SITE}/bakery/menu/dinner", web.requested)

    def test_a_host_name_with_restaurant_in_it_triggers_no_guessing(self):
        site = "https://hangawirestaurant.com"
        web = FakeWeb({
            f"{site}/": html_page(("Menus", "/menus/")),
            f"{site}/menus/": text_page("All our menus"),
        })
        self.crawl("hangawi", "Hangawi", f"{site}/", web)
        self.assertEqual(sorted(web.requested), [f"{site}/", f"{site}/menus/"])

    def test_the_total_number_of_requests_is_still_bounded(self):
        links = [(f"Menu {i}", f"/menu-{i}") for i in range(40)]
        web = FakeWeb({f"{SITE}/": html_page(*links)})  # every link 404s
        self.crawl("cafe", "Cafe", f"{SITE}/", web)
        self.assertLessEqual(len(web.requested) - 1, config.MAX_ADDRESSES_TRIED)


if __name__ == "__main__":
    unittest.main()
