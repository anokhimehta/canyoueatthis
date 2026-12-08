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
from clean import brand_key, clean_file, clean_inspections, find_raw_file, snapshot_date_from_name  # noqa: E402

COLUMNS = [
    "CAMIS", "DBA", "BORO", "BUILDING", "STREET", "ZIPCODE", "PHONE",
    "CUISINE DESCRIPTION", "INSPECTION DATE", "Latitude", "Longitude",
]


def row(camis="1", name="Cafe", boro="Manhattan", building="10", street="Main St", zipcode="10001",
        phone="2125550100", cuisine="American", date="03/01/2026", lat=40.7, lon=-73.9):
    return [camis, name, boro, building, street, zipcode, phone, cuisine, date, lat, lon]


def table(*rows):
    return pd.DataFrame(list(rows), columns=COLUMNS)


def clean(*rows, source_file=None, **kwargs):
    return clean_inspections(table(*rows), source_file=source_file, **kwargs)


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


class BrandKeyTests(unittest.TestCase):
    def test_spellings_of_one_brand_match(self):
        keys = {brand_key(n) for n in ["DUNKIN", "Dunkin'", "DUNKIN' #1234", "dunkin  ", "DUNKIN (#3321)"]}
        self.assertEqual(keys, {"dunkin"})

    def test_apostrophes_are_removed_not_turned_into_spaces(self):
        self.assertEqual(brand_key("DOMINO'S"), "dominos")
        self.assertEqual(brand_key("DOMINOS"), "dominos")
        self.assertEqual(brand_key("DOMINO\u2019S PIZZA #3685"), "dominos pizza")
        self.assertEqual(brand_key("L'INDUSTRIE PIZZERIA"), "lindustrie pizzeria")

    def test_store_numbers_are_removed(self):
        self.assertEqual(brand_key("MCDONALDS # 18093"), "mcdonalds")
        self.assertEqual(brand_key("MCDONALD'S #13068"), "mcdonalds")
        self.assertEqual(brand_key("DOMINO'S (#3321)"), "dominos")
        self.assertEqual(brand_key("STARBUCKS #7277"), "starbucks")

    def test_a_number_that_is_part_of_the_name_stays(self):
        self.assertEqual(brand_key("7 ELEVEN"), "7 eleven")
        self.assertEqual(brand_key("FOOD GALLERY 32"), "food gallery 32")

    def test_legal_endings_and_ampersand(self):
        self.assertEqual(brand_key("STARBUCKS CORPORATION"), "starbucks")
        self.assertEqual(brand_key("TUNG TUNG RESTAURANT INC"), "tung tung restaurant")
        self.assertEqual(brand_key("HALF & HALF"), "half and half")
        self.assertEqual(brand_key("PRINCE STREET PIZZA"), "prince street pizza")

    def test_similar_but_different_names_stay_apart(self):
        keys = {brand_key(n) for n in ["L'INDUSTRIE PIZZERIA", "BURLINGTON INDUSTRIE", "GYP INDUSTRIES INC"]}
        self.assertEqual(len(keys), 3)
        self.assertNotEqual(brand_key("MCDONALDS"), brand_key("MCDONALD AVENUE DINER"))

    def test_variants_that_differ_in_words_stay_separate(self):
        self.assertNotEqual(brand_key("DUNKIN"), brand_key("DUNKIN DONUTS"))
        self.assertNotEqual(brand_key("DUNKIN"), brand_key("DUNKIN' / BASKIN ROBBINS"))

    def test_missing_and_odd_names(self):
        self.assertEqual(brand_key(None), "")
        self.assertEqual(brand_key(float("nan")), "")
        self.assertEqual(brand_key(""), "")
        self.assertEqual(brand_key("INC"), "inc")   # a name made only of a legal ending is kept
        self.assertEqual(brand_key("###"), "")

    def test_column_is_added_and_no_restaurant_is_dropped(self):
        restaurants, report = clean(row("1", name="DUNKIN' #1"), row("2", name="Dunkin"), row("3", name="Smor"))
        self.assertEqual(list(restaurants["brand_key"]), ["dunkin", "dunkin", "smor"])
        self.assertEqual(report["restaurants"], 3)
        self.assertEqual(list(restaurants.columns[:3]), ["camis", "name", "brand_key"])


class ExcludeReasonTests(unittest.TestCase):
    SOURCE = "Results_20261110.csv"   # snapshot 2026-11-10, so a 24 month cutoff is 2024-11-10

    def reasons(self, *rows, **kwargs):
        restaurants, report = clean(*rows, source_file=self.SOURCE, **kwargs)
        return restaurants.set_index("camis")["exclude_reason"], report

    def test_recent_inspection_is_included(self):
        reasons, _ = self.reasons(row("1", date="05/01/2026"))
        self.assertTrue(pd.isna(reasons["1"]))

    def test_only_placeholder_date_is_not_yet_inspected(self):
        reasons, _ = self.reasons(row("1", date="01/01/1900"))
        self.assertEqual(reasons["1"], "not_yet_inspected")

    def test_old_inspection_is_too_old(self):
        reasons, _ = self.reasons(row("1", date="10/01/2024"))
        self.assertEqual(reasons["1"], "inspection_too_old")

    def test_cutoff_day_itself_is_kept(self):
        reasons, _ = self.reasons(row("1", date="11/10/2024"), row("2", date="11/09/2024"))
        self.assertTrue(pd.isna(reasons["1"]))
        self.assertEqual(reasons["2"], "inspection_too_old")

    def test_latest_real_inspection_decides_not_the_oldest(self):
        reasons, _ = self.reasons(row("1", date="01/01/2022"), row("1", date="06/01/2026"))
        self.assertTrue(pd.isna(reasons["1"]))

    def test_cutoff_can_be_changed(self):
        rows = [row("1", date="05/01/2025")]            # about 18 months old
        self.assertTrue(pd.isna(self.reasons(*rows, cutoff_months=24)[0]["1"]))
        self.assertEqual(self.reasons(*rows, cutoff_months=12)[0]["1"], "inspection_too_old")

    def test_no_cutoff_keeps_old_restaurants_but_still_flags_never_inspected(self):
        reasons, report = self.reasons(row("1", date="01/01/2010"), row("2", date="01/01/1900"),
                                       cutoff_months=None)
        self.assertTrue(pd.isna(reasons["1"]))
        self.assertEqual(reasons["2"], "not_yet_inspected")
        self.assertIsNone(report["inspection_cutoff_date"])

    def test_cutoff_counts_back_from_the_file_date_not_today(self):
        # Without a snapshot date in the file name, use the latest inspection in the data.
        restaurants, report = clean(row("1", date="06/01/2026"), row("2", date="05/01/2024"))
        self.assertEqual(report["snapshot_date"], None)
        self.assertEqual(report["inspection_cutoff_date"], "2024-06-01")
        self.assertEqual(restaurants.set_index("camis").loc["2", "exclude_reason"], "inspection_too_old")

    def test_nothing_is_dropped(self):
        restaurants, report = clean(row("1", date="05/01/2026"), row("2", date="01/01/1900"),
                                    row("3", date="01/01/2020"), source_file=self.SOURCE)
        self.assertEqual(len(restaurants), 3)
        self.assertEqual(report["restaurants"], 3)

    def test_report_counts_each_reason(self):
        _, report = self.reasons(row("1", date="05/01/2026"), row("2", date="01/01/1900"),
                                 row("3", date="01/01/1900"), row("4", date="01/01/2020"))
        self.assertEqual(report["restaurants_in_study"], 1)
        self.assertEqual(report["excluded_not_yet_inspected"], 2)
        self.assertEqual(report["excluded_inspection_too_old"], 1)
        self.assertEqual(report["inspection_cutoff_months"], config.INSPECTION_CUTOFF_MONTHS)
        self.assertEqual(report["inspection_cutoff_date"], "2024-11-10")

    def test_cutoff_must_be_positive(self):
        with self.assertRaisesRegex(ValueError, "positive"):
            clean(row("1"), cutoff_months=0)

    def test_included_restaurants_have_blank_reason_in_the_saved_file(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        raw = tmp / self.SOURCE
        table(row("1", date="05/01/2026"), row("2", date="01/01/1900")).to_csv(raw, index=False)
        _, _, paths = clean_file(raw, output_dir=tmp / "out")
        saved = pd.read_csv(paths["table"], dtype=str).set_index("camis")
        self.assertTrue(pd.isna(saved.loc["1", "exclude_reason"]))
        self.assertEqual(saved.loc["2", "exclude_reason"], "not_yet_inspected")


class VenueTests(unittest.TestCase):
    """Schools, cafeterias, caterers, cinemas and stadiums are left out by name."""
    SOURCE = "Results_20261110.csv"

    def reason(self, name, cuisine="American", date="05/01/2026"):
        restaurants, _ = clean(row("1", name=name, cuisine=cuisine, date=date), source_file=self.SOURCE)
        value = restaurants.loc[0, "exclude_reason"]
        return None if pd.isna(value) else value

    def test_ordinary_restaurants_are_kept(self):
        for name in ["Smor", "Dragon Garden", "Old Taco Shop", "College Point Pizza", "Stadium Deli"]:
            self.assertIsNone(self.reason(name), name)

    def test_schools_and_colleges(self):
        self.assertEqual(self.reason("BARNARD COLLEGE - LIZ'S PLACE"), "school")
        self.assertEqual(self.reason("NEW YORK LAW SCHOOL"), "school")
        self.assertEqual(self.reason("STARBUCKS (Fordham University)"), "school")
        self.assertIsNone(self.reason("THE UNIVERSITY CLUB"))

    def test_employee_dining_and_dining_halls(self):
        self.assertEqual(self.reason("GOOGLE EMPLOYEE CAFETERIA/CAFE"), "cafeteria")
        self.assertEqual(self.reason("FOUR SEASONS HOTEL EMPLOYEE DINING"), "cafeteria")
        self.assertEqual(self.reason("JOHN JAY DINING HALL"), "cafeteria")
    def test_a_bare_cafeteria_is_kept(self):
        self.assertIsNone(self.reason("MOODY'S CAFETERIA", cuisine="American"))
        self.assertIsNone(self.reason("TICO'S CAFETERIA", cuisine="Latin American"))
        self.assertIsNone(self.reason("BARKER CAFETERIA", cuisine="Coffee/Tea"))

    def test_caterers_only_when_catering_is_all_it_is(self):
        self.assertEqual(self.reason("BASSETT CATERERS"), "caterer")
        self.assertEqual(self.reason("GENNARO'S CATERING HALL", cuisine="Italian"), "caterer")
        self.assertIsNone(self.reason("EAST CATERING & RESTAURANT", cuisine="Chinese"))
        self.assertIsNone(self.reason("L & M ITALIAN DELI & CATERING"))

    def test_cinemas_but_not_stage_theaters(self):
        self.assertEqual(self.reason("NITEHAWK CINEMA"), "cinema")
        self.assertEqual(self.reason("AMC THEATRES"), "cinema")
        self.assertIsNone(self.reason("LYRIC THEATRE"))

    def test_stadiums_and_arenas(self):
        self.assertEqual(self.reason("CITI FIELD STAND 112"), "stadium_arena")
        self.assertEqual(self.reason("PAISANO NORTH (BARCLAYS CENTER)"), "stadium_arena")
        self.assertIsNone(self.reason("HAMPTON INN-MADISON SQUARE GARDEN AREA"))

    def test_an_inspection_reason_wins_over_a_venue_reason(self):
        self.assertEqual(self.reason("NITEHAWK CINEMA", date="01/01/1900"), "not_yet_inspected")
        self.assertEqual(self.reason("NITEHAWK CINEMA", date="01/01/2020"), "inspection_too_old")

    def test_report_counts_each_venue_reason(self):
        _, report = clean(row("1", name="Smor"), row("2", name="NITEHAWK CINEMA"),
                          row("3", name="BASSETT CATERERS"), source_file=self.SOURCE)
        self.assertEqual(report["restaurants_in_study"], 1)
        self.assertEqual(report["excluded_cinema"], 1)
        self.assertEqual(report["excluded_caterer"], 1)
        self.assertEqual(report["excluded_school"], 0)

    def test_no_restaurant_is_dropped_and_the_excluded_list_is_written(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        raw = tmp / self.SOURCE
        table(row("1", name="Smor"), row("2", name="NITEHAWK CINEMA")).to_csv(raw, index=False)
        restaurants, _, paths = clean_file(raw, output_dir=tmp / "out")
        self.assertEqual(len(restaurants), 2)
        listed = pd.read_csv(paths["venues"], dtype=str)
        self.assertEqual(list(listed["name"]), ["NITEHAWK CINEMA"])
        self.assertEqual(list(listed["exclude_reason"]), ["cinema"])

    def test_the_review_file_is_not_mistaken_for_the_cleaned_table(self):
        # The sampler and the map take the newest restaurants_*.csv in the folder as the table.
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        raw = tmp / self.SOURCE
        table(row("1", name="Smor"), row("2", name="NITEHAWK CINEMA")).to_csv(raw, index=False)
        _, _, paths = clean_file(raw, output_dir=tmp / "out")
        found = sorted((tmp / "out").glob("restaurants_*.csv"))
        self.assertEqual(found, [paths["table"]])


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
