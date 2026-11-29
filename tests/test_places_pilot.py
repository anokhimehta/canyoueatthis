import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from places_pilot import host_of, same_site


class PlacesPilotTests(unittest.TestCase):

    def test_host_ignores_scheme_www_and_case(self):
        self.assertEqual(host_of("http://www.GoldenDinerNY.com/"), "goldendinerny.com")
        self.assertEqual(host_of("goldendinerny.com/menu"), "goldendinerny.com")

    def test_empty_url_has_no_host(self):
        self.assertEqual(host_of(""), "")

    def test_same_site_across_http_https_and_paths(self):
        self.assertTrue(same_site("https://www.winsonbrooklyn.com/bakery", "http://winsonbrooklyn.com/"))

    def test_different_sites_do_not_match(self):
        self.assertFalse(same_site("https://smornyc.com/", "https://smorbakery.com/"))

    def test_empty_never_matches(self):
        self.assertFalse(same_site("", ""))
        self.assertFalse(same_site("https://a.com", ""))


if __name__ == "__main__":
    unittest.main()
