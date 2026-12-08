"""Checks for the crawl and extract pipeline, using small saved pages (no internet needed).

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

import config  # noqa: E402
from crawl import crawl_batch, crawl_site  # noqa: E402
from extract import analyze_page, analyze_restaurant, find_signals  # noqa: E402
from find_links import find_menu_links, find_page_links, section_menu_urls  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
MISSADA_HOME = FIXTURES / "missada_home.html"
SMOR_HOME = FIXTURES / "smor_home.html"
SMOR_MENU = FIXTURES / "smor_east_village_menu.html"

SMOR_URL = "https://www.smornyc.com/"
SMOR_MENU_URLS = [
    "https://www.smornyc.com/new-york-menu/",
    "https://www.smornyc.com/brooklyn-menu/",
]


def ok_html(path: Path) -> dict:
    return {"status": "ok", "content_type": "text/html", "content": path.read_bytes()}


class FakeWeb:
    """Stands in for the internet. Maps URL -> result and counts requests."""

    def __init__(self, pages: dict):
        self.pages = pages
        self.requested = []

    def __call__(self, url: str) -> dict:
        self.requested.append(url)
        return self.pages.get(url, {"status": "http_404", "content_type": None, "content": None})


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.raw = self.tmp / "raw"
        self.outcomes = self.tmp / "outcomes"
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def crawl(self, camis, name, url, web):
        return crawl_site(camis, name, url, fetch_fn=web, delay=0,
                          raw_dir=self.raw, outcomes_dir=self.outcomes)

    def put_pages(self, camis, *files):
        folder = self.raw / camis
        folder.mkdir(parents=True)
        for index, source in enumerate(files):
            shutil.copy(source, folder / f"page_{index}.html")


class ExtractTests(TempDirTestCase):

    def test_generic_allergy_information_is_not_explicit_disclosure(self):
        signals = find_signals(
            "All allergy information is subject to change."
        )
        self.assertFalse(signals["allergen_disclosure"])

    def test_ingredient_description_is_not_explicit_disclosure(self):
        signals = find_signals("Fresh pasta made with eggs.")
        self.assertFalse(signals["allergen_disclosure"])
        self.assertTrue(signals["named_allergens"])

    def test_explicit_allergen_disclosures_are_detected(self):
        for text in ["Salad contains soy", "[Dairy, Gluten, Vegetarian]"]:
            with self.subTest(text=text):
                signals = find_signals(text)
                self.assertTrue(signals["allergen_disclosure"])

    def test_dietary_marker_excludes_wine_producer_name(self):
        signals = find_signals("M&V Tricot")
        self.assertFalse(signals["allergen_labels"])
        self.assertFalse(signals["dietary_labels"])

        signals = find_signals("Roasted vegetables (GF, DF, V)")
        self.assertEqual(sum(signals["allergen_labels"].values()), 2)
        self.assertEqual(sum(signals["dietary_labels"].values()), 1)
        
    def test_miss_ada_has_dietary_and_allergy_guidance(self):
        self.put_pages("ada", MISSADA_HOME)
        result = analyze_restaurant("ada", raw_dir=self.raw)

        self.assertEqual(result["text_length"], 12193)

        counts = result["signal_counts"]
        self.assertGreater(counts["allergy_instructions"], 0)
        self.assertEqual(counts["allergen_disclosure"], 0)
        self.assertGreater(counts["named_allergens"], 0)
        self.assertGreater(counts["allergen_labels"] + counts["dietary_labels"], 0)
        self.assertGreater(counts["cross_contact"], 0)
        self.assertEqual(counts["cross_contact"], 2)

    def test_allergen_free_environment_warning(self):
        signals = find_signals(
            "We cannot provide an allergen free environment."
        )
        self.assertTrue(signals["cross_contact"])

    def test_smor_homepage_has_no_signals(self):
        self.put_pages("smor", SMOR_HOME)
        result = analyze_restaurant("smor", raw_dir=self.raw)
        self.assertEqual(result["text_length"], 2251)
        self.assertEqual(sum(result["signal_counts"].values()), 0)

    def test_smor_menu_page_pattern(self):
        self.put_pages("smor_menu", SMOR_MENU)
        result = analyze_restaurant("smor_menu", raw_dir=self.raw)
        counts = result["signal_counts"]
        self.assertEqual(result["text_length"], 8527)
        self.assertEqual(counts["allergy_instructions"], 0)
        self.assertEqual(counts["cross_contact"], 0)
        self.assertGreater(counts["named_allergens"], 0)
        self.assertGreater(counts["allergen_labels"] + counts["dietary_labels"], 0)

    def test_several_pages_are_read_together(self):
        self.put_pages("smor", SMOR_HOME, SMOR_MENU)
        result = analyze_restaurant("smor", raw_dir=self.raw)
        self.assertGreater(result["text_length"], 2251 + 8000)
        self.assertGreater(result["signal_counts"]["named_allergens"], 0)

    def test_missing_folder_raises(self):
        with self.assertRaises(FileNotFoundError):
            analyze_restaurant("nobody", raw_dir=self.raw)


class DetectorPatternTests(unittest.TestCase):
    def test_advise_allergy_instruction_variations(self):
        examples = [
            "Advise your server if you have allergies.",
            "Please advise our staff of any food allergies.",
            "If you have allergies, advise your server.",
            "Please advise us of any food allergies.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertEqual(
                    sum(signals["allergy_instructions"].values()),
                    1,
                )
                self.assertFalse(signals["allergen_disclosure"])

    def test_order_form_allergy_prompts(self):
        examples = [
            "Have an allergy?",
            "Do you have any food allergies?",
            "Have any allergies?",
            "Please specify any food allergies.",
            "Please list your food allergies.",
            "Indicate any allergies.",
            "Please disclose any food allergies.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertEqual(
                    sum(signals["allergy_instructions"].values()),
                    1,
                )
                self.assertFalse(signals["allergen_disclosure"])

    def test_unrelated_questions_and_prompts(self):
        examples = [
            "Have a reservation?",
            "Do you have any questions?",
            "Please specify your preferred pickup time.",
            "Please list your favorite dishes.",
            "Many customers have food allergies.",
            "Food allergies are common.",
            "Please advise your server of your seating preference.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertFalse(signals["allergy_instructions"])

    def test_allergen_facility_warnings(self):
        examples = [
            "May be produced/stored in a facility that utilizes that allergen.",
            "Manufactured in a facility that also processes peanuts.",
            "Made in a facility that handles milk.",
            "Prepared in a facility that uses sesame.",
            "Stored in a facility that contains allergens.",
            "Processed in the same facility that handles tree nuts.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertEqual(
                    sum(signals["cross_contact"].values()),
                    1,
                )

    def test_shared_production_line_warnings(self):
        examples = [
            "May contain/produced on the same production lines.",
            "Produced on the same production line.",
            "Manufactured on the same production lines.",
            "Processed on the same production line as peanuts.",
            "Made on the same production line as products containing milk.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertEqual(
                    sum(signals["cross_contact"].values()),
                    1,
                )

    def test_unrelated_facility_descriptions(self):
        examples = [
            "Made in a local facility.",
            "Stored in a refrigerated facility.",
            "Manufactured in a facility that uses solar energy.",
            "Produced in a facility that handles packaging.",
            "Our facility is open seven days a week.",
            "Produced on a new production line.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertFalse(signals["cross_contact"])

    def test_every_signal_group_has_exactly_one_label(self):
        """Every signal group must have exactly one corresponding label."""
        self.assertEqual(
            set(config.SIGNAL_PATTERNS),
            set(config.SIGNAL_LABELS),
        )

    def test_named_allergens_alone_are_not_disclosures(self):
        signals = find_signals(
            "Sesame noodles with soy sauce and roasted peanuts."
        )

        self.assertGreater(sum(signals["named_allergens"].values()), 0)
        self.assertEqual(signals["allergen_disclosure"], {})

    def test_contains_language_counts_as_explicit_disclosure(self):
        signals = find_signals(
            "Contains sesame and soy. May contain peanuts."
        )

        self.assertGreater(sum(signals["named_allergens"].values()), 0)
        self.assertEqual(sum(signals["allergen_disclosure"].values()), 2)


    def test_server_instruction_is_separate_from_disclosure(self):
        signals = find_signals(
            "Please let your server know if you have food allergies."
        )

        self.assertGreater(
            sum(signals["allergy_instructions"].values()), 0
        )
        self.assertEqual(signals["allergen_disclosure"], {})
        
    def test_allergy_instruction_variations(self):
        examples = [
            "Please inform us if you have a food allergy.",
            "Please let your server know if you have food allergies.",
            "Please notify our staff of any food allergies.",
            "Tell our team if you have an allergy.",
            "Please alert your server to any food allergies.",
            "Ask your server about allergens.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertEqual(
                    sum(signals["allergy_instructions"].values()),
                    1,
                )

    def test_allergy_instruction_reversed_order(self):
        examples = [
            "If you have any allergies, please inform us.",
            "For food allergies, please notify our staff.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertEqual(
                    sum(signals["allergy_instructions"].values()),
                    1,
                )

    def test_unrelated_instructions_are_not_allergy_instructions(self):
        examples = [
            "Please tell your server if you need more water.",
            "Please inform us of your reservation time.",
            "Our staff is happy to help.",
            "Food allergy information is available online.",
            "Ask your server about today's specials.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertFalse(signals["allergy_instructions"])
                
    def assert_label_counts(self, text, allergen, dietary):
        signals = find_signals(text)
        self.assertEqual(sum(signals["allergen_labels"].values()), allergen)
        self.assertEqual(sum(signals["dietary_labels"].values()), dietary)

    def test_individual_dietary_tags(self):
        for tag in ("v", "vg", "VG", "V", "vo", "vgo"):
            with self.subTest(tag=tag):
                self.assert_label_counts(f"Salad ({tag})", 0, 1)
        for tag in ("gf*", "df", "gf", "GF", "Gf", "DF", "gfo", "dfo", " gf ", "GF*"):
            with self.subTest(tag=tag):
                self.assert_label_counts(f"Pasta ({tag})", 1, 0)

    def test_combined_dietary_tags(self):
        examples = [
            ("Salad (gf, vg)", 1, 1),
            ("Salad (GF, VG)", 1, 1),
            ("Rice Bowl (gf/df)", 2, 0),
            ("Rice Bowl (gf df)", 2, 0),
            ("Tofu Bowl (gf, df, vg)", 2, 1),
            ("Salad (gf*, vg)", 1, 1),
            ("Salad (GF) (vg)", 1, 1),
            ("Salad (GF, df, V, vg, GFO)", 3, 2),
        ]
        for text, allergen, dietary in examples:
            with self.subTest(text=text):
                self.assert_label_counts(text, allergen, dietary)

    def test_full_dietary_terms(self):
        for term in ("gluten", "dairy", "milk", "egg", "fish", "shellfish",
                     "crustacean", "nut", "tree-nut", "peanut", "wheat", "soy", "sesame"):
            with self.subTest(term=term):
                signals = find_signals(f"{term}-free dish")
                self.assertTrue(signals["allergen_labels"])
                self.assertFalse(signals["dietary_labels"])
        for term in ("vegan", "vegetarian"):
            with self.subTest(term=term):
                self.assert_label_counts(f"{term} dish", 0, 1)

    def test_unrelated_text_is_not_a_dietary_marker(self):
        for text in ("M&V Tricot", "gf", "df", "vg", "v", "Available (daily)",
                     "Soup (small)", "Dessert (optional)", "The veganism movement"):
            with self.subTest(text=text):
                self.assert_label_counts(text, 0, 0)

    def test_uppercase_parenthesized_tags_count_once(self):
        for tag, allergen, dietary in (("V", 0, 1), ("GF", 1, 0), ("DF", 1, 0)):
            with self.subTest(tag=tag):
                self.assert_label_counts(f"Dish ({tag})", allergen, dietary)

    def test_contextual_ingredient_exclusions(self):
        import re
        examples = [
            ("Oat milk", []), ("Almond milk", ["almond"]),
            ("Soy milk", ["soy"]), ("Lactose-free milk", ["milk"]),
            ("Whole milk", ["milk"]), ("Eggplant", []),
            ("Eggplant parmesan", ["parmesan"]), ("Egg noodles", ["egg"]),
            ("Peanut butter", ["peanut"]), ("Coconut cream", []),
            ("Heavy cream", ["cream"]), ("Bean curd", []),
            ("Fresh curd", ["curd"]), ("Greek yogurt", ["yogurt"]),
            ("Greek yoghurt", ["yoghurt"]), ("Vegan cheese", []),
            ("Oat milk and whole milk", ["milk"]),
        ]
        for text, expected in examples:
            with self.subTest(text=text):
                hits = find_signals(text)["named_allergens"]
                self.assertEqual(sum(hits.values()), len(expected))
                for word in expected:
                    self.assertTrue(any(re.fullmatch(p, word, re.I) for p in hits))

    def test_contextual_explicit_disclosures(self):
        self.assertFalse(find_signals("Contains oat milk")["allergen_disclosure"])
        for text in ("Contains almonds", "Contains shrimp", "Contains milk"):
            with self.subTest(text=text):
                self.assertTrue(find_signals(text)["allergen_disclosure"])

    def test_egg_matches_the_word_but_not_eggplant(self):
        self.assertEqual(
            find_signals("Eggplant Bharta with smoked onion")["named_allergens"],
            {},
        )
        hits = find_signals(
            "Served with an egg. Contains eggs."
        )["named_allergens"]
        self.assertEqual(sum(hits.values()), 2)

    def test_bracketed_allergen_lists_count_as_per_dish_tags(self):
        text = "Fritters 12 [Dairy, Egg, Gluten] Kulfi 9 [Dairy, Tree Nut] Chaat 13 [Dairy, Vegetarian]"
        hits = find_signals(text)["allergen_disclosure"]
        self.assertEqual(hits.get(config.BRACKETED_ALLERGEN_TAG), 3)

    def test_bracketed_lists_without_an_allergen_do_not_count(self):
        text = "Roasted pineapple [Vegan] Follow us [Instagram] Gift cards [Online]"
        hits = find_signals(text)["allergen_disclosure"]
        self.assertNotIn(config.BRACKETED_ALLERGEN_TAG, hits)

    def test_a_bracket_does_not_swallow_text_between_two_tags(self):
        # The allergen word sits in the second bracket only, so it should count once, not twice
        text = "[Vegan] and then some words [Shellfish]"
        hits = find_signals(text)["allergen_disclosure"]
        self.assertEqual(hits.get(config.BRACKETED_ALLERGEN_TAG), 1)

    def test_shared_facilities_with_allergen_context(self):
        examples = [
            "We use a shared kitchen that handles peanuts.",
            "Our shared equipment may contain allergens.",
            "Gluten is present in our shared fryer.",
            "Allergens may be present in shared equipment.",
            "We cannot guarantee that products are allergen-free because we use shared equipment.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertTrue(signals["cross_contact"])

    def test_unrelated_shared_facility_mentions(self):
        examples = [
            "I began baking in a shared kitchen and selling at farmers markets.",
            "We rent shared kitchen space.",
            "Our restaurant uses shared equipment.",
            "We recently purchased a shared fryer.",
            "We use a shared kitchen. Our menu contains peanuts.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertFalse(signals["cross_contact"])

    def test_ingredient_and_packaging_allergy_guidance(self):
        examples = [
            "See ingredient statement or package for allergens.",
            "Please check packaging for allergen information.",
            "Refer to the ingredient list for allergens.",
            "Read the product label for allergens.",
            "Consult the allergen information before ordering.",
            "See our food allergy guide.",
            "Review our allergen menu.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertTrue(signals["allergy_instructions"])
                self.assertFalse(signals["allergen_disclosure"])

    def test_unrelated_ingredient_and_packaging_guidance(self):
        examples = [
            "See packaging for cooking instructions.",
            "Check the ingredient list for nutritional information.",
            "Read the label for storage instructions.",
            "Refer to our dinner menu.",
            "Consult our nutrition guide.",
            "See our ingredient list. Food allergies are common.",
        ]

        for text in examples:
            with self.subTest(text=text):
                signals = find_signals(text)

                self.assertFalse(signals["allergy_instructions"])
                
    def test_shared_facility_real_world_warnings(self):
        cases = [
            (
                "Our kitchen uses shared equipment, surfaces, "
                "and cooking oils/water. We cannot guarantee "
                "anyitem is free of allergens, gluten, or animal products.",
                True,
            ),
            (
                "Our kitchen uses shared equipment and handles "
                "multiple allergenic ingredients.",
                True,
            ),
            (
                "I began baking in a shared kitchen and selling "
                "at farmers markets, not knowing what to expect.",
                False,
            ),
            (
                "We use a shared kitchen. Our menu contains peanuts.",
                False,
            ),
        ]

        for text, expected in cases:
            with self.subTest(text=text):
                signals = find_signals(text)
                self.assertEqual(
                    bool(signals["cross_contact"]),
                    expected,
                )

class FindLinksTests(unittest.TestCase):
    def test_miss_ada_has_no_menu_links_but_has_platforms(self):
        links, platforms = find_menu_links(MISSADA_HOME, "https://www.missadanyc.com/")
        self.assertEqual(links, [])
        self.assertIn("resy", platforms)
        self.assertIn("toast", platforms)

    def test_smor_menu_links_found_and_platforms_skipped(self):
        links, platforms = find_menu_links(SMOR_HOME, SMOR_URL)
        self.assertEqual(links, SMOR_MENU_URLS)
        self.assertIn("resy", platforms)
        self.assertIn("square", platforms)


class CrawlTests(TempDirTestCase):
    def smor_web(self):
        pages = {SMOR_URL: ok_html(SMOR_HOME)}
        pages.update({url: ok_html(SMOR_MENU) for url in SMOR_MENU_URLS})
        return FakeWeb(pages)

    def test_homepage_and_menu_pages_are_saved(self):
        web = self.smor_web()
        record = self.crawl("smor", "Smor", SMOR_URL, web)
        self.assertEqual(record["outcome"], "ok")
        self.assertEqual([p["file"] for p in record["pages"]], ["page_0.html", "page_1.html", "page_2.html"])
        for page in record["pages"]:
            self.assertTrue((self.raw / "smor" / page["file"]).exists())
        self.assertEqual(web.requested, [SMOR_URL] + SMOR_MENU_URLS)
        saved = json.loads((self.outcomes / "smor.json").read_text())
        self.assertEqual(saved["platforms"], ["resy", "square"])
        self.assertEqual(
            record["menu_discovery_status"],
            "menu_candidates_retrieved",
        )

    def test_crawl_then_extract_finds_the_menu_signals(self):
        self.crawl("smor", "Smor", SMOR_URL, self.smor_web())
        result = analyze_restaurant("smor", raw_dir=self.raw)
        self.assertGreater(result["signal_counts"]["allergen_labels"] + result["signal_counts"]["dietary_labels"], 0)

    def test_blank_url_is_recorded_as_no_website(self):
        web = FakeWeb({})
        record = self.crawl("nosite", "No Site Cafe", "", web)
        self.assertEqual(record["outcome"], "no_website")
        self.assertEqual(record["pages"], [])
        self.assertEqual(web.requested, [])
        self.assertEqual(record["menu_discovery_status"], "no_website")

    def test_failed_homepage_follows_no_links(self):
        web = FakeWeb({SMOR_URL: {"status": "http_404", "content_type": None, "content": None}})
        record = self.crawl("smor", "Smor", SMOR_URL, web)
        self.assertEqual(record["outcome"], "http_404")
        self.assertEqual(len(record["pages"]), 1)
        self.assertIsNone(record["pages"][0]["file"])
        self.assertEqual(web.requested, [SMOR_URL])

    def test_blocked_homepage_is_inaccessible(self):
        web = FakeWeb({
            SMOR_URL: {
                "status": "blocked_by_robots",
                "content_type": None,
                "content": None,
            }
        })

        record = self.crawl("blocked", "Blocked Cafe", SMOR_URL, web)

        self.assertEqual(record["outcome"], "blocked_by_robots")
        self.assertEqual(
            record["menu_discovery_status"],
            "homepage_inaccessible",
        )
        self.assertEqual(len(record["pages"]), 1)
        self.assertEqual(web.requested, [SMOR_URL])

    def test_http_error_homepage_is_inaccessible(self):
        web = FakeWeb({
            SMOR_URL: {
                "status": "http_500",
                "content_type": None,
                "content": None,
            }
        })

        record = self.crawl("error", "Error Cafe", SMOR_URL, web)

        self.assertEqual(record["outcome"], "http_500")
        self.assertEqual(
            record["menu_discovery_status"],
            "homepage_inaccessible",
        )
        self.assertEqual(len(record["pages"]), 1)
        self.assertEqual(web.requested, [SMOR_URL])

    def test_menu_candidate_successfully_retrieved(self):
        record = self.crawl(
            "smor",
            "Smor",
            SMOR_URL,
            self.smor_web(),
        )

        self.assertEqual(
            record["menu_discovery_status"],
            "menu_candidates_retrieved",
        )

    def test_menu_candidate_discovered_but_unavailable(self):
        cafe_url = "https://cafe.example/"

        web = FakeWeb({
            cafe_url: html_page(("Dinner Menu", "/menu")),
            f"{cafe_url}menu": {
                "status": "http_404",
                "content_type": None,
                "content": None,
            },
        })

        record = self.crawl("unavailable", "Cafe", cafe_url, web)

        self.assertEqual(
            record["menu_discovery_status"],
            "menu_links_unavailable",
        )
        self.assertEqual(len(record["pages"]), 2)
        self.assertEqual(record["pages"][1]["status"], "http_404")

    def test_no_menu_candidates_found(self):
        cafe_url = "https://cafe.example/"

        web = FakeWeb({
            cafe_url: html_page(),
        })

        record = self.crawl("nomenu", "Cafe", cafe_url, web)

        self.assertEqual(record["outcome"], "ok")
        self.assertEqual(
            record["menu_discovery_status"],
            "no_menu_links_found",
        )
        self.assertEqual(len(record["pages"]), 1)

    def test_external_platform_found_without_internal_menu(self):
        missada_url = "https://www.missadanyc.com/"

        web = FakeWeb({
            missada_url: ok_html(MISSADA_HOME),
        })

        record = self.crawl(
            "missada",
            "Miss Ada",
            missada_url,
            web,
        )

        self.assertEqual(record["outcome"], "ok")
        self.assertEqual(
            record["menu_discovery_status"],
            "external_platform_found",
        )
        self.assertIn("resy", record["platforms"])
        self.assertIn("toast", record["platforms"])

    def test_pdf_menu_is_saved_and_reported_as_unreadable(self):
        homepage = b'<html><body><a href="/menu.pdf">Dinner</a></body></html>'
        web = FakeWeb({
            "https://cafe.example/": {"status": "ok", "content_type": "text/html", "content": homepage},
            "https://cafe.example/menu.pdf": {"status": "ok", "content_type": "application/pdf", "content": b"%PDF-1.4"},
        })
        record = self.crawl("cafe", "Cafe", "https://cafe.example/", web)
        self.assertEqual([p["file"] for p in record["pages"]], ["page_0.html", "page_1.pdf"])
        result = analyze_restaurant("cafe", raw_dir=self.raw)
        self.assertEqual(result["skipped_files"], ["page_1.pdf"])

    def test_batch_skips_finished_restaurants_unless_forced(self):
        restaurants = [{"camis": "smor", "name": "Smor", "url": SMOR_URL}]
        kwargs = dict(fetch_fn=self.smor_web(), delay=0, raw_dir=self.raw, outcomes_dir=self.outcomes)

        first = list(crawl_batch(restaurants, **kwargs))
        self.assertIsNotNone(first[0][1])

        second = list(crawl_batch(restaurants, **kwargs))
        self.assertIsNone(second[0][1])

        forced = list(crawl_batch(restaurants, force=True, **kwargs))
        self.assertIsNotNone(forced[0][1])


def html_page(*links) -> dict:
    """A tiny page whose body is just links. Each link is (text, href)."""
    body = "".join(f'<a href="{href}">{text}</a> ' for text, href in links)
    content = f"<html><body>{body}</body></html>".encode()
    return {"status": "ok", "content_type": "text/html", "content": content}


def text_page(text: str) -> dict:
    return {"status": "ok", "content_type": "text/html", "content": f"<html><body><p>{text}</p></body></html>".encode()}


class DeepCrawlTests(TempDirTestCase):
    SITE = "https://cafe.example"

    def test_menu_hub_then_menu_page_is_reached(self):
        # Bungalow-style: homepage -> menu hub -> dinner menu and drinks menu
        web = FakeWeb({
            f"{self.SITE}/": html_page(("Menu", "/menu-landing"), ("Reservations", "https://resy.com/x")),
            f"{self.SITE}/menu-landing": html_page(
                ("Menu", "/menu-landing"), ("Dinner Menu", "/menu"), ("Drinks Menu", "/cocktail-menu")),
            f"{self.SITE}/menu": text_page("Spiced Lentil Fritters 12 [Dairy, Gluten] Mango Kulfi 9 [Dairy, Tree Nut]"),
            f"{self.SITE}/cocktail-menu": text_page("Gin and tonic 14"),
        })
        record = self.crawl("cafe", "Cafe", f"{self.SITE}/", web)
        self.assertEqual(
            [p["url"] for p in record["pages"]],
            [f"{self.SITE}/", f"{self.SITE}/menu-landing", f"{self.SITE}/menu", f"{self.SITE}/cocktail-menu"],
        )
        self.assertEqual([p["depth"] for p in record["pages"]], [0, 1, 2, 2])
        self.assertEqual(record["platforms"], ["resy"])
        self.assertEqual(len(web.requested), len(set(web.requested)))  # nothing fetched twice
        result = analyze_restaurant("cafe", raw_dir=self.raw)
        self.assertGreater(result["signal_counts"]["named_allergens"], 0)

    def test_menu_hub_that_links_to_pdfs(self):
        # Golden Diner-style: homepage -> menu hub -> several PDF menus
        pdfs = ["/s/breakfast.pdf", "/s/dinner.pdf", "/s/drinks.pdf", "/s/catering.pdf"]
        pages = {
            f"{self.SITE}/": html_page(("Menu", "/menu")),
            f"{self.SITE}/menu": html_page(
                ("Breakfast", pdfs[0]), ("Dinner", pdfs[1]), ("Drinks", pdfs[2]), ("Catering", pdfs[3])),
        }
        for path in pdfs:
            pages[f"{self.SITE}{path}"] = {"status": "ok", "content_type": "application/pdf", "content": b"%PDF-1.4"}
        record = self.crawl("cafe", "Cafe", f"{self.SITE}/", FakeWeb(pages))
        saved = [p["file"] for p in record["pages"]]
        self.assertEqual(saved, ["page_0.html", "page_1.html", "page_2.pdf", "page_3.pdf", "page_4.pdf", "page_5.pdf"])
        result = analyze_restaurant("cafe", raw_dir=self.raw)
        self.assertEqual(len(result["skipped_files"]), 4)

    def test_depth_limit_stops_a_long_chain(self):
        web = FakeWeb({
            f"{self.SITE}/": html_page(("Menu", "/menu-1")),
            f"{self.SITE}/menu-1": html_page(("More menu", "/menu-2")),
            f"{self.SITE}/menu-2": html_page(("Even more menu", "/menu-3")),
            f"{self.SITE}/menu-3": text_page("too deep"),
        })
        with mock.patch.object(config, "MAX_LINK_DEPTH", 2):
            self.crawl("cafe", "Cafe", f"{self.SITE}/", web)
        self.assertEqual(web.requested, [f"{self.SITE}/", f"{self.SITE}/menu-1", f"{self.SITE}/menu-2"])

    def test_total_page_cap_is_respected(self):
        web = FakeWeb({
            f"{self.SITE}/": html_page(("Menu A", "/menu-a"), ("Menu B", "/menu-b")),
            f"{self.SITE}/menu-a": html_page(("Menu A1", "/menu-a1"), ("Menu A2", "/menu-a2")),
            f"{self.SITE}/menu-b": html_page(("Menu B1", "/menu-b1"), ("Menu B2", "/menu-b2")),
            # the deeper pages exist, so every fetch is saved and the cap is what stops the crawl
            f"{self.SITE}/menu-a1": text_page("Menu A1"),
            f"{self.SITE}/menu-a2": text_page("Menu A2"),
            f"{self.SITE}/menu-b1": text_page("Menu B1"),
            f"{self.SITE}/menu-b2": text_page("Menu B2"),
        })
        with mock.patch.object(config, "MAX_LINKED_PAGES", 3):
            record = self.crawl("cafe", "Cafe", f"{self.SITE}/", web)
        self.assertEqual(len(record["pages"]) - 1, 3)  # not counting the homepage

    def test_pages_that_link_back_are_fetched_once(self):
        web = FakeWeb({
            f"{self.SITE}/": html_page(("Menu", "/menu-1")),
            f"{self.SITE}/menu-1": html_page(("Menu 2", "/menu-2"), ("Home menu", "/")),
            f"{self.SITE}/menu-2": html_page(("Menu 1", "/menu-1"), ("Home menu", "/")),
        })
        self.crawl("cafe", "Cafe", f"{self.SITE}/", web)
        self.assertEqual(sorted(web.requested), sorted(set(web.requested)))
        self.assertEqual(len(web.requested), 3)



class SectionDiscoveryTests(TempDirTestCase):
    SITE = "https://winson.example"

    def test_section_links_are_separate_from_direct_menu_links(self):
        path = self.tmp / "home.html"
        path.write_text(
            '<a href="/restaurant">Restaurant</a>'
            '<a href="/bakery">Bakery</a>'
            '<a href="/bakery/menu">Menu</a>'
        )
        menus, sections, platforms = find_page_links(path, f"{self.SITE}/")
        self.assertEqual(menus, [f"{self.SITE}/bakery/menu"])
        self.assertEqual(sections, [f"{self.SITE}/restaurant", f"{self.SITE}/bakery"])
        self.assertEqual(platforms, [])

    def test_restaurant_section_generates_a_small_set_of_menu_paths(self):
        self.assertEqual(
            section_menu_urls(f"{self.SITE}/restaurant"),
            [f"{self.SITE}/restaurant/dinner", f"{self.SITE}/restaurant/brunch",
             f"{self.SITE}/restaurant/lunch", f"{self.SITE}/restaurant/menu"],
        )

    def test_crawler_finds_unlinked_dinner_and_brunch_pages(self):
        home = html_page(("Restaurant", "/restaurant"), ("Bakery", "/bakery"))
        section = text_page("Welcome to our restaurant. Join us for dinner and brunch.")
        dinner = text_page("Dinner Menu: Noodles 18 [Sesame]")
        brunch = text_page("Brunch Menu: Pancakes 16 [Dairy, Egg]")
        bakery = html_page(("Menu", "/bakery/menu"))
        bakery_menu = text_page("Bakery Menu: Cake 8 [Egg]")
        web = FakeWeb({
            f"{self.SITE}/": home,
            f"{self.SITE}/restaurant": section,
            f"{self.SITE}/bakery": bakery,
            f"{self.SITE}/restaurant/dinner": dinner,
            f"{self.SITE}/restaurant/brunch": brunch,
            f"{self.SITE}/restaurant/lunch": {"status": "http_404", "content_type": None, "content": None},
            f"{self.SITE}/restaurant/menu": {"status": "http_404", "content_type": None, "content": None},
            f"{self.SITE}/bakery/menu": bakery_menu,
        })
        record = self.crawl("winson", "Win Son", f"{self.SITE}/", web)
        found = {p["url"]: p for p in record["pages"]}
        self.assertIn(f"{self.SITE}/restaurant/dinner", found)
        self.assertIn(f"{self.SITE}/restaurant/brunch", found)
        self.assertEqual(found[f"{self.SITE}/restaurant"]["discovery_method"], "section_link")
        self.assertEqual(found[f"{self.SITE}/restaurant/dinner"]["discovery_method"], "url_pattern")
        self.assertEqual(found[f"{self.SITE}/bakery/menu"]["discovery_method"], "menu_page_link")
        self.assertEqual(len(web.requested), len(set(web.requested)))
    
    def test_normalize_url_removes_equivalent_url_variations(self):
        from crawl import _normalize_url

        assert _normalize_url(
            "https://www.example.com/restaurant/dinner/"
        ) == "https://example.com/restaurant/dinner"

        assert _normalize_url(
            "https://example.com/restaurant/dinner#menu"
        ) == "https://example.com/restaurant/dinner"

        assert _normalize_url(
            "https://example.com/restaurant/dinner"
        ) == "https://example.com/restaurant/dinner"


    def test_duplicate_url_discovered_through_multiple_methods_is_fetched_once(self):
        home = html_page(("Restaurant", "/restaurant"))
        section = html_page(("Dinner Menu", "/restaurant/dinner"))
        dinner = text_page("Dinner Menu: Noodles 18 [Sesame]")

        web = FakeWeb({
            f"{self.SITE}/": home,
            f"{self.SITE}/restaurant": section,
            f"{self.SITE}/restaurant/dinner": dinner,
            f"{self.SITE}/restaurant/brunch": {
                "status": "http_404",
                "content_type": None,
                "content": None,
            },
            f"{self.SITE}/restaurant/lunch": {
                "status": "http_404",
                "content_type": None,
                "content": None,
            },
            f"{self.SITE}/restaurant/menu": {
                "status": "http_404",
                "content_type": None,
                "content": None,
            },
        })

        record = self.crawl("duplicate_test", "Duplicate Test", f"{self.SITE}/", web)

        dinner_url = f"{self.SITE}/restaurant/dinner"

        # The dinner page should only be requested once.
        self.assertEqual(web.requested.count(dinner_url), 1)

        # It should only appear once in the saved crawl results.
        saved_dinner_pages = [
            page for page in record["pages"]
            if page["url"] == dinner_url
        ]
        self.assertEqual(len(saved_dinner_pages), 1)

    def test_analyze_page_returns_page_level_signals(self):
        self.put_pages("ada", MISSADA_HOME)

        page = self.raw / "ada" / "page_0.html"
        result = analyze_page(page)

        self.assertEqual(result["file"], "page_0.html")
        self.assertGreater(result["text_length"], 0)
        self.assertGreater(
            sum(result["signal_counts"].values()),
            0
        )
    def test_analyze_restaurant_returns_page_level_results(self):
        self.put_pages("smor", SMOR_HOME, SMOR_MENU)

        result = analyze_restaurant("smor", raw_dir=self.raw)

        self.assertEqual(len(result["pages"]), 2)

        for page in result["pages"]:
            self.assertIn("file", page)
            self.assertIn("text_length", page)
            self.assertIn("signal_counts", page)

    # verifies that PDF text goes through the same allergen detection process as HTML
    def test_pdf_text_is_extracted_and_analyzed(self):
        folder = self.raw / "pdf_test"
        folder.mkdir(parents=True)

        pdf_path = folder / "page_0.pdf"
        pdf_path.write_bytes(b"%PDF-test")

        fake_page = mock.Mock()
        fake_page.extract_text.return_value = "Dinner menu. Contains eggs and sesame."

        fake_reader = mock.Mock()
        fake_reader.pages = [fake_page]

        with mock.patch("extract.PdfReader", return_value=fake_reader):
            result = analyze_restaurant("pdf_test", raw_dir=self.raw)

        self.assertEqual(len(result["pages"]), 1)

        page = result["pages"][0]
        self.assertEqual(page["format"], "pdf")
        self.assertGreater(page["text_length"], 0)
        self.assertGreater(
            page["signal_counts"]["named_allergens"], 0
        )
        self.assertEqual(result["skipped_files"], [])

    # protects against scanned or otherwise unreadable PDFs being mistaken for menus with no allergen information
    def test_pdf_with_no_extractable_text_is_skipped(self):
        folder = self.raw / "empty_pdf"
        folder.mkdir(parents=True)

        pdf_path = folder / "page_0.pdf"
        pdf_path.write_bytes(b"%PDF-test")

        fake_page = mock.Mock()
        fake_page.extract_text.return_value = ""

        fake_reader = mock.Mock()
        fake_reader.pages = [fake_page]

        with mock.patch("extract.PdfReader", return_value=fake_reader):
            result = analyze_restaurant("empty_pdf", raw_dir=self.raw)

        self.assertEqual(result["pages"], [])
        self.assertEqual(result["skipped_files"], ["page_0.pdf"])
        self.assertEqual(result["text_length"], 0)
    
    # confirms that duplicate detection works across formats and that duplicate content isn't counted twice in the restaurant-wide statistics
    def test_duplicate_content_is_detected_across_html_and_pdf(self):
        source = self.tmp / "menu.html"
        source.write_text(
            "<html><body>Contains eggs and sesame.</body></html>",
            encoding="utf-8",
        )

        self.put_pages("duplicate", source)

        pdf_path = self.raw / "duplicate" / "page_1.pdf"
        pdf_path.write_bytes(b"%PDF-test")

        fake_page = mock.Mock()
        fake_page.extract_text.return_value = "Contains eggs and sesame."

        fake_reader = mock.Mock()
        fake_reader.pages = [fake_page]

        with mock.patch("extract.PdfReader", return_value=fake_reader):
            result = analyze_restaurant("duplicate", raw_dir=self.raw)

        self.assertEqual(result["unique_page_count"], 1)
        self.assertEqual(result["duplicate_page_count"], 1)

        self.assertIsNone(result["pages"][0]["duplicate_of"])
        self.assertEqual(
            result["pages"][1]["duplicate_of"], "page_0.html"
        )

        self.assertEqual(
            result["signal_counts"]["named_allergens"],
            result["pages"][0]["signal_counts"]["named_allergens"],
        )

if __name__ == "__main__":
    unittest.main()
