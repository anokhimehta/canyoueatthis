"""One-off check that the Google Places API key works.

Reads GOOGLE_PLACES_KEY from the environment or from .env, sends a single
Text Search request, and prints a short summary. Makes exactly 1 API call.

Run from the project folder:
  python src/places_smoke.py
  python src/places_smoke.py "Smor, 1 Main St, New York"
"""
import json
import os
import sys
from pathlib import Path

import requests

import config

URL = "https://places.googleapis.com/v1/places:searchText"
FIELDS = "places.id,places.displayName,places.formattedAddress,places.websiteUri,places.location"


def load_key() -> str:
    key = os.environ.get("GOOGLE_PLACES_KEY")
    env_file = config.PROJECT_ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text().splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "GOOGLE_PLACES_KEY":
                key = value.strip().strip('"').strip("'")
    if not key:
        sys.exit("No GOOGLE_PLACES_KEY found. Put it in .env or export it.")
    return key


def main() -> None:
    query = sys.argv[1] if len(sys.argv) > 1 else "Golden Diner, New York, NY"
    resp = requests.post(
        URL,
        json={"textQuery": query, "pageSize": 3},
        headers={"X-Goog-Api-Key": load_key(), "X-Goog-FieldMask": FIELDS},
        timeout=config.TIMEOUT_SECONDS,
    )
    print("HTTP status:", resp.status_code)
    if resp.status_code != 200:
        # The error body never contains the key
        print(resp.text)
        sys.exit(1)
    places = resp.json().get("places", [])
    print(f"{len(places)} result(s) for {query!r}")
    for p in places:
        print("-", p.get("displayName", {}).get("text"), "|", p.get("formattedAddress"), "|", p.get("websiteUri"))
    if places:
        print("\nFirst result, raw:")
        print(json.dumps(places[0], indent=2))


if __name__ == "__main__":
    main()
