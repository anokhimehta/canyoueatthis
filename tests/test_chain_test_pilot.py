"""Checks for src/chain_test_pilot.py. No internet or API key needed: Google is faked.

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
from collections import Counter
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import chain_test_pilot as ct  # noqa: E402
from clean import brand_key  # noqa: E402
from places_sample_pilot import RESULT_COLUMNS, write_csv  # noqa: E402

COLUMNS = ["camis", "name", "building", "street", "borough", "zipcode", "phone", "cuisine",
           "latitude", "longitude", "has_valid_coords", "last_inspection", "exclude_reason", "brand_key"]


def restaurant(camis, name, exclude_reason=""):
    return {"camis": str(camis), "name": name, "building": "1", "street": "Main St", "borough": "Manhattan",
            "zipcode": "10001", "phone": "2125550100", "cuisine": "American", "latitude": "40.7",
            "longitude": "-73.9", "has_valid_coords": "True", "last_inspection": "2026-05-01",
            "exclude_reason": exclude_reason, "brand_key": brand_key(name)}


def make_rows():
    rows, camis = [], 1000
    for key, count, _ in ct.BRANDS:
        for _ in range(count + 3):              # a few more than we pick
            camis += 1
            rows.append(restaurant(camis, key.title()))
    for i in range(30):                          # independents, one each
        camis += 1
        rows.append(restaurant(camis, f"Solo Place {i}"))
    return rows


def place():
    return {"places": [{"id": "x", "displayName": {"text": "Name"}, "formattedAddress": "1 Main St",
                        "websiteUri": "https://example.com/"}]}


class PickTests(unittest.TestCase):
    def test_picks_the_wanted_count_per_brand_and_the_independents(self):
        picked, notes = ct.pick(make_rows())
        counts = Counter(brand_key(r["name"]) for r in picked)
        for key, count, _ in ct.BRANDS:
            self.assertEqual(counts[key], count, key)
        self.assertEqual(sum(1 for r in picked if r["test_role"] == "independent"), ct.INDEPENDENTS)
        self.assertEqual(len(picked), sum(c for _, c, _ in ct.BRANDS) + ct.INDEPENDENTS)
        self.assertEqual(notes, [])

    def test_same_picks_every_time_and_sorted(self):
        first, _ = ct.pick(make_rows())
        second, _ = ct.pick(list(reversed(make_rows())))
        self.assertEqual([r["camis"] for r in first], [r["camis"] for r in second])
        self.assertEqual([r["camis"] for r in first], sorted(r["camis"] for r in first))

    def test_a_different_seed_changes_the_picks(self):
        first, _ = ct.pick(make_rows(), seed=1)
        second, _ = ct.pick(make_rows(), seed=2)
        self.assertNotEqual([r["camis"] for r in first], [r["camis"] for r in second])

    def test_a_short_brand_is_noted_and_does_not_fail(self):
        rows = [r for r in make_rows() if brand_key(r["name"]) != "prince street pizza"] \
            + [restaurant(9001, "Prince Street Pizza")]
        picked, notes = ct.pick(rows)
        self.assertEqual(sum(1 for r in picked if brand_key(r["name"]) == "prince street pizza"), 1)
        self.assertEqual(notes, ["Only 1 of 2 wanted for 'prince street pizza' are in the study."])

    def test_independents_never_include_a_named_brand_or_a_repeat(self):
        rows = make_rows() + [restaurant(8001, "Twin Cafe"), restaurant(8002, "Twin Cafe")]
        picked, _ = ct.pick(rows)
        named = {key for key, _, _ in ct.BRANDS}
        for r in picked:
            if r["test_role"] == "independent":
                self.assertNotIn(brand_key(r["name"]), named | {"twin cafe"})

    def test_roles_are_recorded(self):
        picked, _ = ct.pick(make_rows())
        self.assertEqual({r["test_role"] for r in picked},
                         {"chain", "small_brand", "spelling_variant", "same_name_different_business", "independent"})


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.cleaned = self.tmp / "restaurants_2026-11-10.csv"
        write_csv(self.cleaned, make_rows() + [restaurant(7, "Old Place", "inspection_too_old")], COLUMNS)
        for patcher in (mock.patch.object(ct, "OUT_DIR", self.tmp / "out"),
                        mock.patch("places_sample_pilot.time.sleep"),
                        mock.patch.object(ct, "load_key", return_value="k")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_main(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["chain_test_pilot.py", "--cleaned", str(self.cleaned), *args]):
            with contextlib.redirect_stdout(out):
                ct.main()
        return out.getvalue()

    def read(self, name):
        with open(self.tmp / "out" / name, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_default_run_picks_and_makes_no_api_calls(self):
        with mock.patch("places_sample_pilot.search", side_effect=AssertionError("API called")):
            text = self.run_main()
        sample = self.read("sample.csv")
        self.assertEqual(len(sample), 25)
        self.assertEqual(list(sample[0].keys()), ct.SAMPLE_OUT_COLUMNS)
        self.assertIn("No API calls made", text)
        self.assertFalse((self.tmp / "out" / "review.csv").exists())

    def test_lookup_writes_the_review_sheet_in_the_pilot_format(self):
        with mock.patch("places_sample_pilot.search", return_value=place()) as fake:
            text = self.run_main("--lookup")
        review = self.read("review.csv")
        self.assertEqual(len(review), 25)
        self.assertEqual(list(review[0].keys()), RESULT_COLUMNS)
        self.assertEqual(fake.call_count, 25)
        self.assertIn("group_for_crawl.py --review", text)

    def test_lookup_refuses_to_erase_reviews_and_makes_no_calls(self):
        with mock.patch("places_sample_pilot.search", return_value=place()):
            self.run_main("--lookup")
        review = self.read("review.csv")
        review[0]["review"] = "correct"
        write_csv(self.tmp / "out" / "review.csv", review, RESULT_COLUMNS)
        with mock.patch("places_sample_pilot.search", side_effect=AssertionError("API called")):
            with self.assertRaisesRegex(SystemExit, "already has your reviews"):
                self.run_main("--lookup")

    def test_cleaned_table_without_brand_key_is_a_clear_error(self):
        old = self.tmp / "old.csv"
        write_csv(old, [{k: v for k, v in restaurant(1, "A").items() if k != "brand_key"}],
                  [c for c in COLUMNS if c != "brand_key"])
        with mock.patch.object(sys, "argv", ["chain_test_pilot.py", "--cleaned", str(old)]):
            with self.assertRaisesRegex(SystemExit, "brand_key"):
                ct.main()

    def test_the_random_pilot_folder_is_not_touched(self):
        import places_sample_pilot as pilot
        self.assertNotEqual(ct.OUT_DIR, pilot.OUT_ROOT)
        self.assertNotIn(str(pilot.OUT_ROOT), str(self.tmp / "out"))


if __name__ == "__main__":
    unittest.main()
