import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from breakdowns import attach, brand_sizes, build_report, summarize


def result(camis, score):
    return {"camis": camis, "allergen_information_score": score}


class BreakdownTests(unittest.TestCase):

    def setUp(self):
        self.cleaned = [
            {"camis": "1", "brand_key": "big", "borough": "Manhattan", "cuisine": "Pizza", "exclude_reason": ""},
            {"camis": "2", "brand_key": "big", "borough": "Manhattan", "cuisine": "Pizza", "exclude_reason": ""},
            {"camis": "3", "brand_key": "solo", "borough": "Queens", "cuisine": "Thai", "exclude_reason": ""},
            {"camis": "4", "brand_key": "solo2", "borough": "", "cuisine": "Thai", "exclude_reason": ""},
        ]
        self.review = [{"camis": c, "website_type": t} for c, t in
                       [("1", "own_site"), ("2", "own_site"), ("3", "none"), ("4", "own_site")]]
        self.results = [result("1", "4"), result("2", "N/A"), result("3", ""), result("4", "0")]

    def test_brand_sizes_count_the_study_population(self):
        self.assertEqual(brand_sizes(self.cleaned)["big"], 2)

    def test_chain_uses_population_size_not_sample_size(self):
        sizes = Counter({"big": 6, "solo": 1, "solo2": 1})
        rows = attach(self.results, self.review, self.cleaned, sizes, chain_min=5)
        self.assertEqual([r["chain"] for r in rows], [True, True, False, False])

    def test_blank_borough_is_unknown(self):
        rows = attach(self.results, self.review, self.cleaned, Counter(), chain_min=5)
        self.assertEqual(rows[3]["borough"], "Unknown")

    def test_summarize_counts_score_and_tier_four(self):
        rows = attach(self.results, self.review, self.cleaned, Counter(), chain_min=5)
        counts = summarize(rows)
        self.assertEqual(counts, {"n": 4, "own": 3, "scored": 2, "top": 1})

    def test_report_has_all_three_tables_and_hides_small_cuisines(self):
        rows = attach(self.results, self.review, self.cleaned, Counter(), chain_min=5)
        text = build_report(rows, chain_min=5, min_cuisine=3)
        self.assertIn("### By borough", text)
        self.assertIn("| Manhattan | 2 |", text)
        self.assertIn("Not a chain", text)
        self.assertNotIn("| Pizza |", text)


if __name__ == "__main__":
    unittest.main()
