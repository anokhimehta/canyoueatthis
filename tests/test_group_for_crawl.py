"""Checks for src/group_for_crawl.py. No internet needed.

Run from the project folder:
    python -m unittest discover -s tests -v
"""
import contextlib
import csv
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import group_for_crawl as gfc  # noqa: E402
from places_sample_pilot import RESULT_COLUMNS  # noqa: E402


def sheet_row(camis, name, url, kind="own_site", review="correct"):
    row = {column: "" for column in RESULT_COLUMNS}
    row.update({"camis": camis, "name": name, "found_url": url, "website_type": kind, "review": review})
    return row


def by_camis(members):
    return {m["camis"]: m for m in members}


class StatusTests(unittest.TestCase):
    def test_statuses(self):
        cases = [
            (sheet_row("1", "A", "https://a.com"), "eligible"),
            (sheet_row("1", "A", "https://a.com", review=" Correct "), "eligible"),
            (sheet_row("1", "A", "https://a.com", review=""), "not_reviewed"),
            (sheet_row("1", "A", "https://a.com", review="wrong"), "review_wrong"),
            (sheet_row("1", "A", "https://a.com", review="unsure"), "review_unsure"),
            (sheet_row("1", "A", "https://a.com", review="corect"), "review_unrecognized"),
            (sheet_row("1", "A", "", kind="none", review=""), "no_website"),
            (sheet_row("1", "A", "", kind="no_result", review=""), "no_website"),
            (sheet_row("1", "A", "", kind="api_error", review=""), "api_error"),
            (sheet_row("1", "A", "https://instagram.com/p/x", kind="social_or_listing"), "not_own_site"),
            (sheet_row("1", "A", "https://doordash.com/a", kind="ordering_or_booking"), "not_own_site"),
        ]
        for row, expected in cases:
            self.assertEqual(gfc.status_of(row, include_unreviewed=False), expected, row)

    def test_include_unreviewed_only_changes_empty_review_cells(self):
        self.assertEqual(gfc.status_of(sheet_row("1", "A", "https://a.com", review=""), True), "eligible")
        self.assertEqual(gfc.status_of(sheet_row("1", "A", "https://a.com", review="wrong"), True), "review_wrong")
        self.assertEqual(gfc.status_of(sheet_row("1", "A", "", kind="none", review=""), True), "no_website")


class SiteTests(unittest.TestCase):
    def test_subdomains_share_the_main_domain(self):
        for url in ["https://www.dunkindonuts.com/locations/x", "https://locations.dunkindonuts.com/en/ny/y?utm_source=g",
                    "http://dunkindonuts.com"]:
            self.assertEqual(gfc.site_of(url), "dunkindonuts.com", url)

    def test_country_style_endings_keep_three_parts(self):
        self.assertEqual(gfc.site_of("https://shop.example.co.uk/menu"), "example.co.uk")

    def test_shared_site_builders_keep_the_full_host(self):
        self.assertEqual(gfc.site_of("https://sobaya.square.site/menu"), "sobaya.square.site")
        self.assertEqual(gfc.site_of("https://goldendragon.wixsite.com/home"), "goldendragon.wixsite.com")

    def test_odd_urls(self):
        self.assertEqual(gfc.site_of("http://127.0.0.1:8000/x"), "127.0.0.1")
        self.assertEqual(gfc.site_of("localhost"), "localhost")
        self.assertEqual(gfc.site_of(""), "")
        self.assertEqual(gfc.site_of("https://"), "")


class GroupingTests(unittest.TestCase):
    def test_subdomains_of_one_brand_group_together(self):
        rows = [sheet_row("1", "DUNKIN", "https://www.dunkindonuts.com/locations/us/ny/store-1"),
                sheet_row("2", "DUNKIN'", "https://locations.dunkindonuts.com/en/ny/new-york/48-w-37th-st/352201")]
        crawl, members = gfc.group_rows(rows)
        self.assertEqual(len(crawl), 1)
        self.assertEqual({m["site"] for m in members}, {"dunkindonuts.com"})
        self.assertEqual({m["group_size"] for m in members}, {2})

    def test_same_name_on_different_site_builder_pages_stays_apart(self):
        rows = [sheet_row("1", "GOLDEN DRAGON", "https://golden-a.square.site"),
                sheet_row("2", "GOLDEN DRAGON", "https://golden-b.square.site")]
        crawl, _ = gfc.group_rows(rows)
        self.assertEqual([c["camis"] for c in crawl], ["1", "2"])

    def test_same_brand_and_host_is_one_crawl(self):
        rows = [
            sheet_row("300", "L'INDUSTRIE PIZZERIA", "https://www.lindustrie.com/"),
            sheet_row("100", "L'INDUSTRIE PIZZERIA", "https://lindustrie.com/west-village"),
            sheet_row("200", "L'INDUSTRIE PIZZERIA", "http://lindustrie.com"),
        ]
        crawl, members = gfc.group_rows(rows)
        self.assertEqual(crawl, [{"camis": "100", "name": "L'INDUSTRIE PIZZERIA",
                                  "url": "https://lindustrie.com/west-village"}])
        for member in members:
            self.assertEqual((member["rep_camis"], member["group_size"]), ("100", 3))

    def test_representative_is_the_lowest_camis_by_number(self):
        rows = [sheet_row("9", "Smor", "https://smor.com"), sheet_row("10", "Smor", "https://smor.com")]
        crawl, _ = gfc.group_rows(rows)
        self.assertEqual(crawl[0]["camis"], "9")

    def test_same_name_different_website_stays_apart(self):
        rows = [sheet_row("1", "MARIO'S DELI", "https://mariosdeli-a.com"),
                sheet_row("2", "MARIO'S DELI", "https://mariosdeli-b.com")]
        crawl, members = gfc.group_rows(rows)
        self.assertEqual([c["camis"] for c in crawl], ["1", "2"])
        self.assertEqual({m["group_size"] for m in members}, {1})

    def test_same_website_different_brand_stays_apart(self):
        rows = [sheet_row("1", "Cafe One", "https://sites.example.com/a"),
                sheet_row("2", "Cafe Two", "https://sites.example.com/b")]
        crawl, _ = gfc.group_rows(rows)
        self.assertEqual(len(crawl), 2)

    def test_names_that_differ_in_words_stay_apart_even_on_one_host(self):
        rows = [sheet_row("1", "DOMINO'S", "https://dominos.com"),
                sheet_row("2", "DOMINOS PIZZA #3685", "https://www.dominos.com/x")]
        crawl, _ = gfc.group_rows(rows)
        self.assertEqual([c["camis"] for c in crawl], ["1", "2"])

    def test_dominos_variants_with_the_same_key_group(self):
        rows = [sheet_row("1", "DOMINO'S", "https://dominos.com"),
                sheet_row("2", "DOMINOS #3685", "https://www.dominos.com/x"),
                sheet_row("3", "Domino's (#3321)", "https://dominos.com/y")]
        crawl, members = gfc.group_rows(rows)
        self.assertEqual(len(crawl), 1)
        self.assertEqual({m["group_size"] for m in members}, {3})

    def test_rows_that_are_not_crawled_keep_their_reason_and_no_group(self):
        rows = [sheet_row("1", "A", "https://a.com"), sheet_row("2", "B", "", kind="none", review=""),
                sheet_row("3", "C", "https://facebook.com/c", kind="social_or_listing")]
        crawl, members = gfc.group_rows(rows)
        self.assertEqual([c["camis"] for c in crawl], ["1"])
        lookup = by_camis(members)
        self.assertEqual((lookup["2"]["status"], lookup["2"]["rep_camis"], lookup["2"]["group_size"]),
                         ("no_website", "", ""))
        self.assertEqual(lookup["3"]["status"], "not_own_site")

    def test_a_wrong_match_does_not_pull_a_group_member_out_of_its_group(self):
        rows = [sheet_row("1", "Smor", "https://smor.com"), sheet_row("2", "Smor", "https://smor.com", review="wrong"),
                sheet_row("3", "Smor", "https://smor.com")]
        _, members = gfc.group_rows(rows)
        self.assertEqual(by_camis(members)["2"]["status"], "review_wrong")
        self.assertEqual(by_camis(members)["3"]["group_size"], 2)

    def test_every_row_appears_in_the_groups_output(self):
        rows = [sheet_row("1", "A", "https://a.com"), sheet_row("2", "B", "", kind="none", review="")]
        _, members = gfc.group_rows(rows)
        self.assertEqual([m["camis"] for m in members], ["1", "2"])

    def test_unreadable_url_is_treated_as_no_website(self):
        crawl, members = gfc.group_rows([sheet_row("1", "A", "https://")])
        self.assertEqual(crawl, [])
        self.assertEqual(members[0]["status"], "no_website")


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.review = self.tmp / "review.csv"
        rows = [sheet_row("1", "L'INDUSTRIE PIZZERIA", "https://lindustrie.com"),
                sheet_row("2", "L'INDUSTRIE PIZZERIA", "https://lindustrie.com/x"),
                sheet_row("3", "Smor", "https://smor.com", review=""),
                sheet_row("4", "Gone", "", kind="none", review="")]
        with open(self.review, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=RESULT_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)

    def run_main(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["group_for_crawl.py", "--review", str(self.review), *args]):
            with contextlib.redirect_stdout(out):
                gfc.main()
        return out.getvalue()

    def read(self, name):
        with open(self.tmp / name, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_writes_both_files_and_a_summary(self):
        text = self.run_main()
        self.assertEqual([r["camis"] for r in self.read("crawl_table.csv")], ["1"])
        self.assertEqual(len(self.read("groups.csv")), 4)
        self.assertIn("Crawl jobs (one per group): 1", text)
        self.assertIn("Not crawled, not_reviewed: 1", text)
        self.assertIn("Group of 2: L'INDUSTRIE PIZZERIA (lindustrie.com)", text)
        self.assertEqual(list(self.read("groups.csv")[0].keys()), gfc.GROUP_COLUMNS)

    def test_include_unreviewed_adds_the_unreviewed_site(self):
        self.run_main("--include-unreviewed")
        self.assertEqual([r["camis"] for r in self.read("crawl_table.csv")], ["1", "3"])

    def test_crawl_table_is_accepted_by_the_crawler(self):
        self.run_main()
        import cli
        loaded = cli.load_table(self.tmp / "crawl_table.csv")
        self.assertEqual(loaded, [{"camis": "1", "name": "L'INDUSTRIE PIZZERIA", "url": "https://lindustrie.com"}])

    def test_missing_sheet_is_a_clear_error(self):
        with mock.patch.object(sys, "argv", ["group_for_crawl.py", "--review", str(self.tmp / "nope.csv")]):
            with self.assertRaisesRegex(SystemExit, "not found"):
                gfc.main()


if __name__ == "__main__":
    unittest.main()
