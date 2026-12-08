"""Checks for src/tiers.py and src/build_map.py. No internet needed.

Run from the project folder:
    python -m unittest discover -s tests -v
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import build_map as bm  # noqa: E402
import tiers  # noqa: E402


def result(**fields):
    """A results.csv row that was crawled and extracted, with the signal counts overridden."""
    row = {"camis": "1", "name": "TEST", "site": "test.com", "status": "eligible", "crawl_outcome": "ok",
           "extraction_status": "completed", "unique_text_length": "500",
           "allergy_instructions": "0", "allergen_disclosure": "0", "named_allergens": "0",
           "dish_markers": "0", "cross_contact": "0"}
    row.update(fields)
    return row


def cleaned(camis="1", **fields):
    row = {"camis": camis, "name": "TEST", "borough": "Manhattan", "building": "10", "street": "MAIN STREET",
           "zipcode": "10001", "cuisine": "Thai", "latitude": "40.73", "longitude": "-73.98",
           "has_valid_coords": "True", "exclude_reason": ""}
    row.update(fields)
    return row


class AssignTierTests(unittest.TestCase):
    def test_no_signals_is_nothing_found(self):
        self.assertEqual(tiers.assign_tier(result()), "nothing_found")

    def test_named_allergens_or_dietary_labels_are_some_labeling(self):
        self.assertEqual(tiers.assign_tier(result(named_allergens="3")), "some_labeling")
        self.assertEqual(tiers.assign_tier(result(dish_markers="2")), "some_labeling")

    def test_instructions_or_cross_contact_are_allergy_aware(self):
        self.assertEqual(tiers.assign_tier(result(allergy_instructions="1")), "allergy_aware")
        self.assertEqual(tiers.assign_tier(result(cross_contact="1")), "allergy_aware")

    def test_disclosure_is_explicit(self):
        self.assertEqual(tiers.assign_tier(result(allergen_disclosure="1")), "explicit")

    def test_highest_tier_wins(self):
        row = result(allergen_disclosure="1", allergy_instructions="4", named_allergens="9", dish_markers="9")
        self.assertEqual(tiers.assign_tier(row), "explicit")
        row = result(allergy_instructions="1", named_allergens="30", dish_markers="30")
        self.assertEqual(tiers.assign_tier(row), "allergy_aware")

    def test_unreadable_rows_are_unknown(self):
        blank = {"allergy_instructions": "", "allergen_disclosure": "", "named_allergens": "",
                 "dish_markers": "", "cross_contact": ""}
        cases = [
            result(status="no_website", extraction_status="", unique_text_length="", **blank),
            result(extraction_status="not_evaluated", unique_text_length="0", **blank),
            result(extraction_status="completed", unique_text_length="0"),
            result(extraction_status="not_extracted", unique_text_length=""),
        ]
        for row in cases:
            self.assertEqual(tiers.assign_tier(row), "unknown", row)

    def test_every_tier_key_is_listed_once_and_has_text_and_colour(self):
        keys = [tier["key"] for tier in tiers.TIERS]
        self.assertEqual(len(keys), len(set(keys)))
        for tier in tiers.TIERS:
            self.assertTrue(tier["label"] and tier["description"])
            self.assertRegex(tier["color"], r"^#[0-9a-f]{6}$")
        for row in [result(), result(named_allergens="1"), result(cross_contact="1"),
                    result(allergen_disclosure="1"), result(extraction_status="not_evaluated")]:
            self.assertIn(tiers.assign_tier(row), keys)


class SignalsAndReasonsTests(unittest.TestCase):
    def test_signals_found_lists_only_groups_that_fired(self):
        found = tiers.signals_found(result(cross_contact="2", dish_markers="1"))
        self.assertEqual(found, [tiers.SIGNAL_NAMES["dish_markers"], tiers.SIGNAL_NAMES["cross_contact"]])
        self.assertEqual(tiers.signals_found(result()), [])

    def test_unknown_reason_is_empty_for_readable_rows(self):
        self.assertEqual(tiers.unknown_reason(result()), "")

    def test_unknown_reasons(self):
        self.assertIn("website", tiers.unknown_reason(result(status="no_website", extraction_status="")))
        self.assertIn("listing", tiers.unknown_reason(result(status="not_own_site", extraction_status="")))
        self.assertIn("automated", tiers.unknown_reason(
            result(extraction_status="not_evaluated", crawl_outcome="blocked_by_robots")))
        self.assertIn("could not read", tiers.unknown_reason(result(extraction_status="not_evaluated")))


class DataPrepTests(unittest.TestCase):
    def test_has_coordinates(self):
        self.assertTrue(bm.has_coordinates(cleaned()))
        self.assertFalse(bm.has_coordinates(cleaned(latitude="", longitude="")))
        self.assertFalse(bm.has_coordinates(cleaned(has_valid_coords="False")))
        self.assertFalse(bm.has_coordinates(cleaned(latitude="0", longitude="0")))
        self.assertFalse(bm.has_coordinates(cleaned(latitude="abc")))

    def test_address_of(self):
        self.assertEqual(bm.address_of(cleaned()), "10 Main Street, Manhattan 10001")
        self.assertEqual(bm.address_of(cleaned(building="", zipcode="")), "Main Street, Manhattan")

    def test_pretty(self):
        self.assertEqual(bm.pretty("JOE'S PIZZA"), "Joe's Pizza")
        self.assertEqual(bm.pretty("WEST 9TH STREET"), "West 9th Street")
        self.assertEqual(bm.pretty("A & B-CAFE"), "A & B-Cafe")
        self.assertEqual(bm.pretty(""), "")

    def test_site_url(self):
        self.assertEqual(bm.site_url("a.com"), "https://a.com")
        self.assertEqual(bm.site_url("http://a.com/x"), "http://a.com/x")
        self.assertEqual(bm.site_url(""), "")

    def test_build_features_keeps_good_rows_and_counts_the_rest(self):
        results = [result(camis="1"), result(camis="2"), result(camis="3"), result(camis="4"), result(camis="5")]
        table = [cleaned("1"), cleaned("2", latitude=""), cleaned("3", exclude_reason="not_yet_inspected"),
                 cleaned("4")]
        features, skipped = bm.build_features(results, table)
        self.assertEqual([f["id"] for f in features], ["1", "4"])
        self.assertEqual(skipped["no valid coordinates"], 1)
        self.assertEqual(skipped["excluded: not_yet_inspected"], 1)
        self.assertEqual(skipped["not in the cleaned table"], 1)

    def test_feature_fields(self):
        features, _ = bm.build_features([result(name="JOE'S PIZZA", cross_contact="1")], [cleaned()])
        feature = features[0]
        self.assertEqual(feature["name"], "Joe's Pizza")
        self.assertEqual(feature["tier"], "allergy_aware")
        self.assertEqual(feature["site"], "https://test.com")
        self.assertEqual(feature["cuisine"], "Thai")
        self.assertIsInstance(feature["lat"], float)


class RenderPageTests(unittest.TestCase):
    def embedded(self, page):
        match = re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S)
        return json.loads(match.group(1))

    def test_page_embeds_the_data_and_every_tier(self):
        features, skipped = bm.build_features([result()], [cleaned()])
        page = bm.render_page(features, skipped, "table.csv")
        data = self.embedded(page)
        self.assertEqual(len(data["restaurants"]), 1)
        self.assertEqual([t["key"] for t in data["tiers"]], tiers.TIER_KEYS)
        self.assertNotIn("__DATA__", page)
        for part in ("{z}", "{x}", "{y}"):
            self.assertIn(part, data["tiles"]["url"])
        self.assertNotIn("cartocdn", page)

    def test_text_cannot_close_the_script_tag(self):
        features, skipped = bm.build_features([result(name="</script><b>x")], [cleaned()])
        page = bm.render_page(features, skipped, "table.csv")
        self.assertEqual(page.count("</script>"), 3)  # leaflet, data, page code
        self.assertEqual(self.embedded(page)["restaurants"][0]["name"], "</Script><B>X")

    def test_page_names_the_disclaimer(self):
        page = bm.render_page([], {}, "table.csv")
        self.assertIn("not a safety rating", page.lower())


if __name__ == "__main__":
    unittest.main()
