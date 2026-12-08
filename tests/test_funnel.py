import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import config
from funnel import build_funnel, format_markdown

SIGNALS = dict.fromkeys(config.SIGNAL_PATTERNS, "0")


def result(camis, status="eligible", result_from="self", size="1", crawl="ok", menu="menu_candidates_retrieved",
           extraction="completed", **signals):
    row = {"camis": camis, "status": status, "result_from": result_from, "group_size": size,
           "crawl_outcome": crawl, "menu_discovery_status": menu, "extraction_status": extraction,
           "detector_version": config.DETECTOR_VERSION if extraction else "", **SIGNALS}
    row.update({k: str(v) for k, v in signals.items()})
    return row


REVIEW = [{"website_type": t} for t in ["own_site"] * 5 + ["none", "social_or_listing"]]


class FunnelTests(unittest.TestCase):

    def setUp(self):
        self.results = [
            result("1", allergen_disclosure=2),                                    # explicit
            result("2", named_allergens=5),                                         # signal, not explicit
            result("3"),                                                            # completed, nothing
            result("4", crawl="http_429", menu="", extraction="not_evaluated"),     # not retrieved
            result("5", size="2"),                                                  # group of two: rep
            result("6", result_from="group", size="2"),                             # ... and its copy
            result("7", status="no_website", result_from="", size="", crawl="", menu="", extraction=""),
        ]
        self.funnel = build_funnel(REVIEW, self.results)

    def test_places_step(self):
        self.assertEqual(self.funnel["places"]["own_site"], 5)
        self.assertEqual(self.funnel["sample"], 7)

    def test_groups_and_restaurants_differ_only_for_shared_groups(self):
        self.assertEqual(self.funnel["crawled"], {"groups": 5, "restaurants": 6})
        self.assertEqual(self.funnel["homepage"], {"groups": 4, "restaurants": 5})
        self.assertEqual(self.funnel["shared_restaurants"], 2)

    def test_signals(self):
        self.assertEqual(self.funnel["explicit"], {"groups": 1, "restaurants": 1})
        self.assertEqual(self.funnel["signals"]["named_allergens"], {"groups": 1, "restaurants": 1})
        self.assertEqual(self.funnel["no_signal"], {"groups": 2, "restaurants": 3})

    def test_dropouts_are_listed(self):
        self.assertEqual(self.funnel["crawl_outcomes"]["http_429"], 1)
        self.assertEqual(self.funnel["status"]["no_website"], 1)

    def test_markdown_has_each_step(self):
        text = format_markdown(self.funnel)
        for heading in ["Step 1", "Step 2", "Step 3", "Where restaurants dropped out"]:
            self.assertIn(heading, text)

    def test_places_only_stops_after_step_one(self):
        text = format_markdown(build_funnel(REVIEW, []), places_only=True)
        self.assertIn("Step 1", text)
        self.assertNotIn("Step 2", text)

    def test_empty_run_does_not_crash(self):
        self.assertIn("Restaurants in the sample: 0", format_markdown(build_funnel([], [])))

    def test_separate_label_categories(self):
        rows = [
            result("1", allergen_labels=1),
            result("2", dietary_labels=1),
        ]
        funnel = build_funnel([], rows)
        self.assertEqual(funnel["signals"]["allergen_labels"]["restaurants"], 1)
        self.assertEqual(funnel["signals"]["dietary_labels"]["restaurants"], 1)
        self.assertEqual(funnel["explicit"]["restaurants"], 1)
        self.assertEqual(funnel["no_signal"]["restaurants"], 0)

    def test_awareness_is_not_explicit_disclosure(self):
        rows = [
            result("1", allergy_instructions=1),
            result("2", cross_contact=1),
        ]
        funnel = build_funnel([], rows)
        self.assertEqual(funnel["explicit"]["restaurants"], 0)

    def test_not_crawled_is_excluded(self):
        rows = [result("1", crawl="not_crawled", extraction="")]
        funnel = build_funnel([], rows)
        self.assertEqual(funnel["crawled"], {"groups": 0, "restaurants": 0})

    def test_score_distribution(self):
        rows = [
            result("1", allergen_information_score=4),
            result("2", allergen_information_score=0),
            result("3", allergen_information_score=""),
            result("4", status="no_website", result_from=""),
        ]
        funnel = build_funnel([], rows)
        self.assertEqual(funnel["score_distribution"], {"4": 1, "0": 1, "N/A": 2})
        text = format_markdown(funnel)
        self.assertIn("Step 4", text)
        self.assertIn("| N/A | 2 | 50% |", text)


if __name__ == "__main__":
    unittest.main()
