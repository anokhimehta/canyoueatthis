
from pathlib import Path
from bs4 import BeautifulSoup

RAW_DIR = Path("data/raw")

for html_file in sorted(RAW_DIR.glob("*/homepage.html")):
    html = html_file.read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "html.parser")

    print("\n" + "=" * 65)
    print(f"RESTAURANT: {html_file.parent.name}")
    print("=" * 65)

    print(f"HTML file size: {len(html)} characters")
    print(f"Page title: {soup.title.get_text(strip=True) if soup.title else 'No title'}")

    body = soup.body

    if body:
        print(f"Body HTML size: {len(str(body))} characters")
        print("\nFirst 800 characters of visible page text:")
        print(body.get_text(" ", strip=True)[:800])
    else:
        print("No body element found.")

    print("\nScripts found:", len(soup.find_all("script")))
    print("Links found:", len(soup.find_all("a")))
