"""Unit tests for the Allergen Information Score."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from scoring import calculate_score


class ScoringTests(unittest.TestCase):
    def setUp(self):
        self.result = {
            "extraction_status": "completed",
            "menu_discovery_status": "menu_candidates_retrieved",
            "allergy_instructions": 0,
            "cross_contact": 0,
            "dietary_labels": 0,
            "named_allergens": 0,
            "allergen_labels": 0,
            "allergen_disclosure": 0,
        }

    def test_no_signals_scores_zero(self):
        self.assertEqual(calculate_score(self.result), 0)

    def test_each_signal_group(self):
        for group, expected in [
            ("allergy_instructions", 1), ("cross_contact", 1),
            ("dietary_labels", 2), ("named_allergens", 3),
            ("allergen_labels", 4), ("allergen_disclosure", 4),
        ]:
            with self.subTest(group=group):
                self.assertEqual(calculate_score({**self.result, group: 1}), expected)

    def test_highest_applicable_score_wins(self):
        for updates, expected in [
            ({"allergy_instructions": 1, "dietary_labels": 1}, 2),
            ({"dietary_labels": 1, "named_allergens": 1}, 3),
            ({"named_allergens": 1, "allergen_labels": 1}, 4),
            ({"named_allergens": 1, "allergen_disclosure": 1}, 4),
        ]:
            with self.subTest(updates=updates):
                self.assertEqual(calculate_score({**self.result, **updates}), expected)

    def test_frequency_does_not_change_score(self):
        self.assertEqual(calculate_score({**self.result, "cross_contact": 100}), 1)
        self.assertEqual(calculate_score({**self.result, "named_allergens": 100, "allergen_labels": 1}), 4)

    def test_unavailable_menu_without_signals_is_unknown(self):
        for status in ["no_menu_links_found", "external_platform_found", "menu_links_unavailable", "homepage_inaccessible", ""]:
            with self.subTest(status=status):
                self.assertIsNone(calculate_score({**self.result, "menu_discovery_status": status}))

    def test_positive_homepage_signals_can_be_scored(self):
        self.assertEqual(calculate_score({**self.result, "menu_discovery_status": "no_menu_links_found", "allergy_instructions": 1}), 1)

    def test_incomplete_extraction_is_unknown_even_with_signals(self):
        for status in ["not_evaluated", "not_extracted", "incomplete_signals", "running", "failed", ""]:
            with self.subTest(status=status):
                self.assertIsNone(calculate_score({**self.result, "extraction_status": status, "allergen_disclosure": 1}))

    def test_empty_result_is_unknown(self):
        self.assertIsNone(calculate_score({}))


if __name__ == "__main__":
    unittest.main()
