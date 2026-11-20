import csv
from pathlib import Path
from crawl import crawl_one

INPUT_FILE = Path("data/restaurant_test_set.csv")


def run_pilot():
    with INPUT_FILE.open("r", encoding="utf-8") as file:
        restaurants = csv.DictReader(file)

        for restaurant in restaurants:
            print(f"\nCrawling: {restaurant['name']}")

            result = crawl_one(
                camis=restaurant["camis"],
                name=restaurant["name"],
                url=restaurant["url"]
            )

            print(f"Status: {result['homepage_status']}")


if __name__ == "__main__":
    run_pilot()