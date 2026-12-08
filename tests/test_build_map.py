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
    """A results.csv row that was crawled and extracted, score 0 unless overridden."""
    row = {"camis": "1", "name": "TEST", "site": "test.com", "status": "eligible", "crawl_outcome": "ok",
           "extraction_status": "completed", "unique_text_length": "500",
           "allergy_instructions": "0", "allergen_disclosure": "0", "named_allergens": "0",
           "allergen_labels": "0", "dietary_labels": "0", "cross_contact": "0",
           "allergen_information_score": "0"}
    row.update(fields)
    return row


def cleaned(camis="1", **fields):
    row = {"camis": camis, "name": "TEST", "borough": "Manhattan", "building": "10", "street": "MAIN STREET",
           "zipcode": "10001", "cuisine": "Thai", "latitude": "40.73", "longitude": "-73.98",
           "has_valid_coords": "True", "exclude_reason": ""}
    row.update(fields)
    return row


class AssignTierTests(unittest.TestCase):
    def test_each_score_maps_to_its_tier(self):
        for score in range(5):
            self.assertEqual(tiers.assign_tier(result(allergen_information_score=str(score))), f"score_{score}")

    def test_blank_or_invalid_score_is_unknown(self):
        for value in ["", "N/A", "5", "-1", "abc", "2.5"]:
            self.assertEqual(tiers.assign_tier(result(allergen_information_score=value)), "unknown", value)

    def test_missing_score_column_is_unknown(self):
        row = result()
        del row["allergen_information_score"]
        self.assertEqual(tiers.assign_tier(row), "unknown")

    def test_tier_comes_from_the_score_not_the_signal_counts(self):
        row = result(allergen_information_score="1", allergen_disclosure="5", named_allergens="9")
        self.assertEqual(tiers.assign_tier(row), "score_1")
        row = result(allergen_information_score="", allergen_disclosure="5")
        self.assertEqual(tiers.assign_tier(row), "unknown")

    def test_tiers_run_from_unknown_to_score_4(self):
        self.assertEqual(tiers.TIER_KEYS, ["unknown", "score_0", "score_1", "score_2", "score_3", "score_4"])

    def test_every_tier_key_is_listed_once_and_has_text_and_colour(self):
        keys = [tier["key"] for tier in tiers.TIERS]
        self.assertEqual(len(keys), len(set(keys)))
        colours = [tier["color"] for tier in tiers.TIERS]
        self.assertEqual(len(colours), len(set(colours)))
        for tier in tiers.TIERS:
            self.assertTrue(tier["label"] and tier["description"])
            self.assertRegex(tier["color"], r"^#[0-9a-f]{6}$")
        for score in list(range(5)) + [""]:
            self.assertIn(tiers.assign_tier(result(allergen_information_score=str(score))), keys)


class SignalsAndReasonsTests(unittest.TestCase):
    def test_signals_found_lists_only_groups_that_fired(self):
        found = tiers.signals_found(result(cross_contact="2", allergen_labels="1"))
        self.assertEqual(found, [tiers.SIGNAL_NAMES["allergen_labels"], tiers.SIGNAL_NAMES["cross_contact"]])
        self.assertEqual(tiers.signals_found(result()), [])

    def test_both_label_groups_have_their_own_name(self):
        self.assertIn("allergen_labels", tiers.SIGNAL_NAMES)
        self.assertIn("dietary_labels", tiers.SIGNAL_NAMES)
        self.assertNotIn("dish_markers", tiers.SIGNAL_NAMES)
        self.assertNotEqual(tiers.SIGNAL_NAMES["allergen_labels"], tiers.SIGNAL_NAMES["dietary_labels"])

    def test_unknown_reason_is_empty_for_rows_with_a_score(self):
        self.assertEqual(tiers.unknown_reason(result()), "")
        self.assertEqual(tiers.unknown_reason(result(allergen_information_score="4")), "")

    def test_unknown_reasons(self):
        blank = {"allergen_information_score": ""}
        self.assertIn("website", tiers.unknown_reason(result(status="no_website", extraction_status="", **blank)))
        self.assertIn("listing", tiers.unknown_reason(result(status="not_own_site", extraction_status="", **blank)))
        self.assertIn("automated", tiers.unknown_reason(
            result(extraction_status="not_evaluated", crawl_outcome="blocked_by_robots", **blank)))
        self.assertIn("could not read", tiers.unknown_reason(result(extraction_status="not_evaluated", **blank)))

    def test_site_read_but_no_menu_found_says_so(self):
        reason = tiers.unknown_reason(result(allergen_information_score="", menu_discovery_status="no_menu_links_found"))
        self.assertIn("could not find a menu", reason)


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
        features, _ = bm.build_features(
            [result(name="JOE'S PIZZA", cross_contact="1", allergen_information_score="1")], [cleaned()])
        feature = features[0]
        self.assertEqual(feature["name"], "Joe's Pizza")
        self.assertEqual(feature["tier"], "score_1")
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
