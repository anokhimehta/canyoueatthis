"""Checks for src/places_sample_pilot.py. No internet or API key needed: Google is faked.

Run from the project folder:
    python -m unittest discover -s tests -v
"""
import contextlib
import csv
import io
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import places_sample_pilot as pilot  # noqa: E402

CLEANED_COLUMNS = ["camis", "name", "building", "street", "borough", "zipcode", "phone", "cuisine",
                   "latitude", "longitude", "has_valid_coords", "last_inspection", "exclude_reason"]


def restaurant(camis="1", name="Smor", building="1", street="Main St", borough="Manhattan",
               zipcode="10001", phone="2125550100", exclude_reason="", coords=True):
    return {
        "camis": camis, "name": name, "building": building, "street": street, "borough": borough,
        "zipcode": zipcode, "phone": phone, "cuisine": "American",
        "latitude": "40.7" if coords else "", "longitude": "-73.9" if coords else "",
        "has_valid_coords": "True" if coords else "False",
        "last_inspection": "2026-05-01", "exclude_reason": exclude_reason,
    }


def place(name="Smor", address="1 Main St, New York, NY 10001, USA", url="https://smornyc.com/",
          phone="(212) 555-0100", status="OPERATIONAL", place_id="abc"):
    return {"places": [{"id": place_id, "displayName": {"text": name}, "formattedAddress": address,
                        "websiteUri": url, "nationalPhoneNumber": phone, "businessStatus": status}]}


def write_cleaned(path: Path, rows: list) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CLEANED_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


class WebsiteTypeTests(unittest.TestCase):
    def test_types(self):
        cases = {
            "": "none",
            "https://www.smornyc.com/": "own_site",
            "https://www.facebook.com/smor": "social_or_listing",
            "https://m.facebook.com/smor": "social_or_listing",
            "https://www.instagram.com/smor/": "social_or_listing",
            "https://linktr.ee/smor": "social_or_listing",
            "https://www.yelp.com/biz/smor": "social_or_listing",
            "https://www.doordash.com/store/1": "ordering_or_booking",
            "https://order.toasttab.com/online/smor": "ordering_or_booking",
            "https://resy.com/cities/ny/smor": "ordering_or_booking",
            "https://notfacebook.com/": "own_site",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(pilot.website_type(url), expected)






class SampleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.rows = [restaurant(camis=str(1000 + i), name=f"Place {i}") for i in range(50)]

    def test_same_seed_gives_same_sample(self):
        self.assertEqual(pilot.draw_sample(self.rows, 10, 42), pilot.draw_sample(self.rows, 10, 42))

    def test_different_seed_gives_different_sample(self):
        self.assertNotEqual(pilot.draw_sample(self.rows, 10, 1), pilot.draw_sample(self.rows, 10, 2))

    def test_input_order_does_not_change_the_sample(self):
        shuffled = list(self.rows)
        random.Random(0).shuffle(shuffled)
        self.assertEqual(pilot.draw_sample(self.rows, 10, 42), pilot.draw_sample(shuffled, 10, 42))

    def test_size_and_order(self):
        sample = pilot.draw_sample(self.rows, 10, 42)
        self.assertEqual(len(sample), 10)
        self.assertEqual([r["camis"] for r in sample], sorted(r["camis"] for r in sample))
        self.assertEqual(len(pilot.draw_sample(self.rows, 500, 42)), 50)

    def test_exclude_already_drawn_leaves_no_overlap(self):
        first = pilot.draw_sample(self.rows, 10, 1)
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        path = tmp / "sample.csv"
        pilot.write_csv(path, first, list(first[0]))
        rest = pilot.exclude_already_drawn(self.rows, path)
        self.assertEqual(len(rest), len(self.rows) - 10)
        self.assertFalse({r["camis"] for r in first} & {r["camis"] for r in pilot.draw_sample(rest, 20, 2)})

    def test_only_in_study_restaurants_are_used(self):
        path = self.tmp / "restaurants_2026-11-10.csv"
        write_cleaned(path, [restaurant("1"), restaurant("2", exclude_reason="not_yet_inspected"),
                             restaurant("3", exclude_reason="inspection_too_old"), restaurant("4")])
        self.assertEqual([r["camis"] for r in pilot.load_study_restaurants(path)], ["1", "4"])

    def test_old_table_without_exclude_reason_is_a_clear_error(self):
        path = self.tmp / "old.csv"
        path.write_text("camis,name\n1,Smor\n")
        with self.assertRaisesRegex(SystemExit, "exclude_reason"):
            pilot.load_study_restaurants(path)


class LookupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch("places_sample_pilot.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.calls = []

    def fake_search(self, query, key):
        self.calls.append(query)
        return place()

    def test_cache_prevents_a_second_api_call(self):
        row = restaurant()
        pilot.lookup(row, "k", self.tmp, search_fn=self.fake_search)
        pilot.lookup(row, "k", self.tmp, search_fn=self.fake_search)
        self.assertEqual(len(self.calls), 1)

    def test_refresh_calls_again(self):
        row = restaurant()
        pilot.lookup(row, "k", self.tmp, search_fn=self.fake_search)
        pilot.lookup(row, "k", self.tmp, refresh=True, search_fn=self.fake_search)
        self.assertEqual(len(self.calls), 2)

    def test_an_api_error_is_recorded_and_the_run_continues(self):
        def flaky(query, key):
            if "Bad" in query:
                raise requests.ConnectionError("network down")
            return place()

        rows = [restaurant("1", name="Bad Cafe"), restaurant("2", name="Smor")]
        results = pilot.run_lookup(rows, "k", self.tmp, search_fn=flaky)
        self.assertEqual([r["website_type"] for r in results], ["api_error", "own_site"])
        self.assertFalse((self.tmp / "1.json").exists(), "errors must not be cached")






class QueryAndResultTests(unittest.TestCase):
    def test_query_has_name_address_borough_and_zip(self):
        self.assertEqual(pilot.build_query(restaurant()), "Smor, 1 Main St, Manhattan, NY 10001")

    def test_query_without_zip(self):
        self.assertEqual(pilot.build_query(restaurant(zipcode="")), "Smor, 1 Main St, Manhattan, NY")

    def test_result_from_a_place(self):
        result = pilot.make_result(restaurant(), place(name="Smor NYC"))
        self.assertEqual((result["found_name"], result["website_type"]), ("Smor NYC", "own_site"))

    def test_no_result(self):
        result = pilot.make_result(restaurant(), {})
        self.assertEqual((result["found_name"], result["found_url"], result["website_type"]), ("", "", "no_result"))

    def test_place_without_a_website(self):
        result = pilot.make_result(restaurant(), place(url=""))
        self.assertEqual(result["website_type"], "none")


class SummaryAndScoreTests(unittest.TestCase):
    def test_summary_counts(self):
        results = [pilot.make_result(restaurant(), place()), pilot.make_result(restaurant(), {})]
        text = pilot.summarize(results)
        self.assertIn("Restaurants looked up: 2", text)
        self.assertIn("own_site: 1 (50%)", text)
        self.assertIn("no_result: 1 (50%)", text)

    def test_score_with_nothing_reviewed(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        path = tmp / "review.csv"
        pilot.write_csv(path, [pilot.make_result(restaurant(), place())], pilot.RESULT_COLUMNS)
        self.assertIn("No rows reviewed", pilot.score(path))


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.cleaned = self.tmp / "restaurants_2026-11-10.csv"
        write_cleaned(self.cleaned, [restaurant(str(i), name=f"Place {i}") for i in range(1, 21)]
                      + [restaurant("99", exclude_reason="inspection_too_old")])
        for patcher in (mock.patch.object(pilot, "OUT_ROOT", self.tmp / "out"),
                        mock.patch("places_sample_pilot.time.sleep"),
                        mock.patch.object(pilot, "load_key", return_value="k")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_main(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["places_sample_pilot.py", "--cleaned", str(self.cleaned), *args]):
            with contextlib.redirect_stdout(out):
                pilot.main()
        return out.getvalue()

    def read(self, name, seed=42, n=5):
        with open(self.tmp / "out" / f"seed{seed}_n{n}" / name, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_default_run_draws_a_sample_and_makes_no_api_calls(self):
        with mock.patch.object(pilot, "search", side_effect=AssertionError("API called")):
            text = self.run_main("--n", "5")
        sample = self.read("sample.csv")
        self.assertEqual(len(sample), 5)
        self.assertNotIn("99", [r["camis"] for r in sample])
        self.assertIn("No API calls made", text)
        self.assertFalse((self.tmp / "out" / "seed42_n5" / "review.csv").exists())

    def test_lookup_writes_the_review_sheet(self):
        with mock.patch.object(pilot, "search", return_value=place()) as fake:
            text = self.run_main("--n", "5", "--lookup")
        review = self.read("review.csv")
        self.assertEqual(len(review), 5)
        self.assertEqual(list(review[0].keys()), pilot.RESULT_COLUMNS)
        self.assertEqual(fake.call_count, 5)
        self.assertIn("Restaurants looked up: 5", text)
        self.assertEqual(review[0]["found_url"], "https://smornyc.com/")
        self.assertEqual(review[0]["website_type"], "own_site")
        self.assertEqual(review[0]["review"], "")

    def test_limit_looks_up_only_that_many(self):
        with mock.patch.object(pilot, "search", return_value=place()) as fake:
            self.run_main("--n", "5", "--lookup", "--limit", "2")
        self.assertEqual(fake.call_count, 2)
        self.assertEqual(len(self.read("review.csv")), 2)

    def test_rerun_uses_the_cache(self):
        with mock.patch.object(pilot, "search", return_value=place()) as fake:
            self.run_main("--n", "5", "--lookup")
            self.run_main("--n", "5", "--lookup")
        self.assertEqual(fake.call_count, 5)

    def test_lookup_refuses_to_erase_reviews_and_makes_no_calls(self):
        with mock.patch.object(pilot, "search", return_value=place()):
            self.run_main("--n", "5", "--lookup")
        review = self.read("review.csv")
        review[0]["review"] = "correct"
        path = self.tmp / "out" / "seed42_n5" / "review.csv"
        pilot.write_csv(path, review, pilot.RESULT_COLUMNS)
        with mock.patch.object(pilot, "search", side_effect=AssertionError("API called")):
            with self.assertRaisesRegex(SystemExit, "already has your reviews"):
                self.run_main("--n", "5", "--lookup")
        self.assertEqual(self.read("review.csv")[0]["review"], "correct")

    def test_lookup_again_is_fine_while_nothing_is_reviewed(self):
        with mock.patch.object(pilot, "search", return_value=place()):
            self.run_main("--n", "5", "--lookup")
            self.run_main("--n", "5", "--lookup", "--limit", "2")
        self.assertEqual(len(self.read("review.csv")), 2)

    def test_score_command(self):
        with mock.patch.object(pilot, "search", return_value=place()):
            self.run_main("--n", "5", "--lookup")
        review = self.read("review.csv")
        review[0]["review"] = "correct"
        pilot.write_csv(self.tmp / "out" / "seed42_n5" / "review.csv", review, pilot.RESULT_COLUMNS)
        self.assertIn("Reviewed 1 of 5", self.run_main("--n", "5", "--score"))


if __name__ == "__main__":
    unittest.main()
