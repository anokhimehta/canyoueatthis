import requests
from pathlib import Path
from bs4 import BeautifulSoup

pages = {
    "dinner": "https://winsonbrooklyn.com/restaurant/dinner",
    "brunch": "https://winsonbrooklyn.com/restaurant/brunch",
}

folder = Path("data/raw/test_win_son")
folder.mkdir(parents=True, exist_ok=True)

for name, url in pages.items():
    response = requests.get(url, timeout=15)

    print(f"\n{name.upper()}")
    print("Status:", response.status_code)
    print("Final URL:", response.url)
    print("HTML size:", len(response.text))

    if response.status_code == 200:
        (folder / f"{name}.html").write_text(
            response.text, encoding="utf-8"
        )

        soup = BeautifulSoup(response.text, "html.parser")
        print("Title:", soup.title.get_text(strip=True) if soup.title else "None")
        print("Visible text:", len(soup.get_text(" ", strip=True)))