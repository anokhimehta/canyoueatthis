import json
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

USER_AGENT = "NYU-BigData-AllergenStudy/0.1 (am16455@nyu.edu)"
DELAY_SECONDS = 2
RAW_DIR = Path("data/raw")
OUT_DIR = Path("data/outcomes")


def allowed_by_robots(url: str) -> bool:
    parts = urlparse(url)
    rp = RobotFileParser()
    rp.set_url(f"{parts.scheme}://{parts.netloc}/robots.txt")
    try:
        rp.read()
    except Exception:
        return True  # no readable robots.txt; decide with your partner if you want to be stricter
    return rp.can_fetch(USER_AGENT, url)


def fetch(url: str):
    """Return (status_label, response_or_None)."""
    if not allowed_by_robots(url):
        return "blocked_by_robots", None
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=15)
    except requests.RequestException:
        return "site_broken", None
    if resp.status_code != 200:
        return f"http_{resp.status_code}", None
    return "ok", resp


def crawl_one(camis: str, name: str, url: str):
    folder = RAW_DIR / camis
    folder.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    status, resp = fetch(url)
    if resp is not None:
        (folder / "homepage.html").write_text(resp.text, encoding="utf-8")

    record = {"camis": camis, "name": name, "url": url, "homepage_status": status}
    (OUT_DIR / f"{camis}.json").write_text(json.dumps(record, indent=2))
    time.sleep(DELAY_SECONDS)
    return record


if __name__ == "__main__":
    # Fill these in yourself: CAMIS from your DOHMH data, URL from Google Places
    # print(crawl_one(camis="test_missada", name="Miss Ada", url="https://www.missadanyc.com/"))
    print(crawl_one(camis="test_smor_ev", name="Smor", url="https://www.smornyc.com/new-york-menu/"))