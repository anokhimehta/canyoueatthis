
from pathlib import Path
from extract import visible_text, print_report

RAW_DIR = Path("data/raw")


def run_extraction():
    html_files = sorted(RAW_DIR.glob("*/homepage.html"))

    if not html_files:
        print("No HTML files found.")
        return

    print(f"Found {len(html_files)} restaurant websites.")

    for html_file in html_files:
        restaurant_id = html_file.parent.name

        print("\n\n")
        print("=" * 70)
        print(f"RESTAURANT: {restaurant_id}")
        print("=" * 70)

        text = visible_text(html_file)
        print_report(text)


if __name__ == "__main__":
    run_extraction()
