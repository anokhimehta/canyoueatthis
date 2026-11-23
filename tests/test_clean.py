"""Checks for src/clean.py, using a tiny made-up inspection file (no real data needed).

Run from the project folder:
    python -m unittest discover -s tests -v
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import config  # noqa: E402
from clean import clean_file, clean_inspections, find_raw_file, snapshot_date_from_name  # noqa: E402

COLUMNS = [
    "CAMIS", "DBA", "BORO", "BUILDING", "STREET", "ZIPCODE", "PHONE",
    "CUISINE DESCRIPTION", "INSPECTION DATE", "Latitude", "Longitude",
]


def row(camis="1", name="Cafe", boro="Manhattan", building="10", street="Main St", zipcode="10001",
        phone="2125550100", cuisine="American", date="03/01/2026", lat=40.7, lon=-73.9):
    return [camis, name, boro, building, street, zipcode, phone, cuisine, date, lat, lon]


def table(*rows):
    return pd.DataFrame(list(rows), columns=COLUMNS)


def clean(*rows, source_file=None):
    return clean_inspections(table(*rows), source_file=source_file)


class CleanTests(unittest.TestCase):
    def test_one_row_per_restaurant(self):
        restaurants, report = clean(row("1"), row("1", date="05/01/2026"), row("2"))
        self.assertEqual(list(restaurants["camis"]), ["1", "2"])
        self.assertEqual(report["restaurants"], 2)

    def test_fully_duplicate_rows_are_dropped_and_counted(self):
        restaurants, report = clean(row("1"), row("1"), row("1"))
        self.assertEqual(report["raw_rows"], 3)
        self.assertEqual(report["duplicate_rows_dropped"], 2)
        self.assertEqual(restaurants.loc[0, "n_inspection_dates"], 1)

    def test_last_inspection_is_the_latest_real_date(self):
        restaurants, _ = clean(row("1", date="03/01/2025"), row("1", date="05/01/2026"),
                               row("1", date="01/01/1900"))
        self.assertEqual(restaurants.loc[0, "last_inspection"], pd.Timestamp("2026-05-01"))
        self.assertTrue(restaurants.loc[0, "has_real_inspection_date"])

    def test_placeholder_date_becomes_missing_not_a_1900_date(self):
        restaurants, report = clean(row("1", date="01/01/1900"), row("2"))
        first = restaurants[restaurants["camis"] == "1"].iloc[0]
        self.assertTrue(pd.isna(first["last_inspection"]))
        self.assertFalse(first["has_real_inspection_date"])
        self.assertEqual(report["restaurants_without_real_inspection_date"], 1)

    def test_borough_zero_is_missing(self):
        restaurants, report = clean(row("1", boro="0"), row("2"))
        self.assertTrue(pd.isna(restaurants.loc[0, "borough"]))
        self.assertEqual(restaurants.loc[1, "borough"], "Manhattan")
        self.assertEqual(report["restaurants_missing_borough"], 1)

    def test_zero_or_blank_coordinates_are_missing(self):
        restaurants, report = clean(row("1", lat=0, lon=0), row("2", lat=None, lon=None), row("3"))
        self.assertEqual(list(restaurants["has_valid_coords"]), [False, False, True])
        self.assertTrue(pd.isna(restaurants.loc[0, "latitude"]))
        self.assertEqual(report["restaurants_without_valid_coords"], 2)

    def test_counts_are_per_restaurant_not_per_row(self):
        # One restaurant with three bad rows must count once.
        _, report = clean(row("1", zipcode=None, boro="0", lat=0, lon=0),
                          row("1", zipcode=None, boro="0", lat=0, lon=0, date="05/01/2026"),
                          row("1", zipcode=None, boro="0", lat=0, lon=0, date="06/01/2026"),
                          row("2"))
        self.assertEqual(report["restaurants_missing_zipcode"], 1)
        self.assertEqual(report["restaurants_missing_borough"], 1)
        self.assertEqual(report["restaurants_without_valid_coords"], 1)

    def test_text_is_trimmed_and_empty_text_is_missing(self):
        restaurants, report = clean(row("1", name="  Joe's   Pizza ", phone="   "))
        self.assertEqual(restaurants.loc[0, "name"], "Joe's Pizza")
        self.assertTrue(pd.isna(restaurants.loc[0, "phone"]))
        self.assertEqual(report["restaurants_missing_phone"], 1)

    def test_missing_column_is_a_clear_error(self):
        with self.assertRaisesRegex(ValueError, "missing column"):
            clean_inspections(table(row()).drop(columns=["DBA"]))

    def test_unreadable_dates_stop_the_run(self):
        with self.assertRaisesRegex(ValueError, "could not be read"):
            clean(row("1", date="not a date"), row("2", date="also bad"))

    def test_snapshot_date_comes_from_the_file_name(self):
        self.assertEqual(snapshot_date_from_name("DOHMH_Results_20261110.csv"), "2026-11-10")
        self.assertIsNone(snapshot_date_from_name("results.csv"))
        self.assertIsNone(snapshot_date_from_name("results_20269999.csv"))

    def test_source_and_snapshot_are_recorded_on_every_row(self):
        restaurants, report = clean(row("1"), row("2"), source_file="data/raw/Results_20261110.csv")
        self.assertEqual(set(restaurants["source_file"]), {"Results_20261110.csv"})
        self.assertEqual(set(restaurants["snapshot_date"]), {"2026-11-10"})
        self.assertEqual(report["snapshot_date"], "2026-11-10")


class CleanFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write_raw(self, name="Results_20261110.csv"):
        path = self.tmp / name
        table(row("00123", zipcode="01234", phone="0123456789"), row("2", boro="0")).to_csv(path, index=False)
        return path

    def test_writes_table_and_report_named_by_snapshot(self):
        _, report, paths = clean_file(self.write_raw(), output_dir=self.tmp / "out")
        self.assertEqual(paths["table"].name, "restaurants_2026-11-10.csv")
        self.assertEqual(paths["report"].name, "restaurants_2026-11-10_report.json")
        self.assertEqual(json.loads(paths["report"].read_text())["restaurants"], 2)

    def test_ids_zip_and_phone_keep_their_leading_zeros(self):
        _, _, paths = clean_file(self.write_raw(), output_dir=self.tmp / "out")
        saved = pd.read_csv(paths["table"], dtype=str)
        self.assertEqual(saved.loc[0, "camis"], "00123")
        self.assertEqual(saved.loc[0, "zipcode"], "01234")
        self.assertEqual(saved.loc[0, "phone"], "0123456789")

    def test_saved_dates_are_plain_iso_dates(self):
        _, _, paths = clean_file(self.write_raw(), output_dir=self.tmp / "out")
        saved = pd.read_csv(paths["table"], dtype=str)
        self.assertEqual(saved.loc[0, "last_inspection"], "2026-03-01")

    def test_find_raw_file_picks_the_newest_and_explains_when_none(self):
        with self.assertRaisesRegex(FileNotFoundError, "raw data"):
            find_raw_file(self.tmp)
        for date in ["20261001", "20261110"]:
            (self.tmp / config.RAW_INSPECTION_GLOB.replace("*", date)).write_text("x")
        self.assertTrue(find_raw_file(self.tmp).name.endswith("20261110.csv"))


if __name__ == "__main__":
    unittest.main()
