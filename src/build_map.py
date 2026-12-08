"""Build the restaurant map: one static HTML page with the data inside it.

Reads two files the pipeline already writes and changes nothing:
  results.csv                        from join_results.py (signals and score for every sampled restaurant)
  data/cleaned/restaurants_*.csv     from clean.py (address, cuisine, coordinates)
and writes index.html next to results.csv, in a map/ folder.

  python src/build_map.py --n 100 --seed 42
  python src/build_map.py --results path/to/results.csv --restaurants path/to/restaurants.csv

Open index.html in a browser. The page needs internet for the map tiles and the Leaflet library.
Restaurants without valid coordinates or with an exclude_reason are left off and counted in the page.
Each tier is a value of allergen_information_score (calculated by src/scoring.py); names and colours live in src/tiers.py.
"""
import argparse
import csv
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

import config
import tiers
from places_sample_pilot import OUT_ROOT, shown

TEMPLATE_PATH = Path(__file__).resolve().parent / "map_template.html"
CLEANED_DIR = config.PROJECT_ROOT / "data" / "cleaned"

# The map background. Esri's light grey canvas needs no key. CARTO's tiles now show an "API KEY REQUIRED"
# watermark without a free key, which is why they are not used. Change this one setting to switch.
TILE_LAYER = {
    "url": "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    "attribution": "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
    "maxZoom": 16,
}


def read_rows(path: Path) -> list:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def latest_cleaned() -> Path:
    """The newest cleaned restaurant table (the report json next to it is not a table)."""
    files = sorted(CLEANED_DIR.glob("restaurants_*.csv"))
    if not files:
        raise SystemExit(f"No cleaned table found in {shown(CLEANED_DIR)}. Run src/clean.py first.")
    return files[-1]


def pretty(text: str) -> str:
    """JOE'S PIZZA -> Joe's Pizza and 9TH AVENUE -> 9th Avenue (str.title() gives Joe'S and 9Th)."""
    return re.sub(r"[A-Za-z0-9']+", lambda match: match.group().capitalize(), text or "")


def parse_coordinate(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def has_coordinates(restaurant: dict) -> bool:
    """True when the cleaned row has a valid latitude and longitude inside the New York City area."""
    lat = parse_coordinate(restaurant.get("latitude"))
    lon = parse_coordinate(restaurant.get("longitude"))
    if lat is None or lon is None or restaurant.get("has_valid_coords") == "False":
        return False
    return 40.4 <= lat <= 41.0 and -74.3 <= lon <= -73.6


def address_of(restaurant: dict) -> str:
    street = " ".join(part for part in [restaurant.get("building", "").strip(),
                                        pretty(restaurant.get("street", "").strip())] if part)
    place = " ".join(part for part in [restaurant.get("borough", "").strip(),
                                       restaurant.get("zipcode", "").strip()] if part)
    return ", ".join(part for part in [street, place] if part)


def site_url(site: str) -> str:
    site = (site or "").strip()
    if not site:
        return ""
    return site if site.startswith(("http://", "https://")) else "https://" + site


def build_features(results: list, cleaned: list) -> tuple:
    """(features, skipped) where skipped counts the rows left off the map and why."""
    by_camis = {row["camis"]: row for row in cleaned}
    features = []
    skipped = Counter()
    for row in results:
        restaurant = by_camis.get(row["camis"])
        if restaurant is None:
            skipped["not in the cleaned table"] += 1
        elif restaurant.get("exclude_reason"):
            skipped["excluded: " + restaurant["exclude_reason"]] += 1
        elif not has_coordinates(restaurant):
            skipped["no valid coordinates"] += 1
        else:
            features.append({
                "id": row["camis"],
                "name": pretty(row.get("name") or restaurant.get("name", "")),
                "address": address_of(restaurant),
                "borough": restaurant.get("borough", "").strip(),
                "cuisine": restaurant.get("cuisine", "").strip(),
                "lat": parse_coordinate(restaurant["latitude"]),
                "lon": parse_coordinate(restaurant["longitude"]),
                "tier": tiers.assign_tier(row),
                "signals": tiers.signals_found(row),
                "reason": tiers.unknown_reason(row),
                "site": site_url(row.get("site", "")),
            })
    return features, skipped


def render_page(features: list, skipped: Counter, source: str) -> str:
    """The template with the data filled in. '</' is escaped so the data cannot close the script tag."""
    payload = {
        "restaurants": features,
        "tiers": tiers.TIERS,
        "tiles": TILE_LAYER,
        "skipped": dict(skipped),
        "source": source,
        "built": date.today().isoformat(),
    }
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE_PATH.read_text(encoding="utf-8").replace("__DATA__", data)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the restaurant map page.")
    parser.add_argument("--n", type=int, default=100, help="sample size of the run (default 100)")
    parser.add_argument("--seed", type=int, default=42, help="sample seed of the run (default 42)")
    parser.add_argument("--results", type=Path, help="results.csv (default: the run's folder)")
    parser.add_argument("--restaurants", type=Path, help="cleaned table (default: newest in data/cleaned)")
    parser.add_argument("--output", type=Path, help="output folder (default: map/ next to results.csv)")
    args = parser.parse_args()

    run_dir = OUT_ROOT / f"seed{args.seed}_n{args.n}"
    results_path = args.results or run_dir / "results.csv"
    if not results_path.exists():
        raise SystemExit(f"Missing {shown(results_path)}. Run src/join_results.py first.")
    cleaned_path = args.restaurants or latest_cleaned()

    features, skipped = build_features(read_rows(results_path), read_rows(cleaned_path))
    out_dir = args.output or results_path.parent / "map"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "index.html"
    out_path.write_text(render_page(features, skipped, cleaned_path.name), encoding="utf-8")

    counts = Counter(feature["tier"] for feature in features)
    print(f"Wrote {shown(out_path)}: {len(features)} restaurants on the map.")
    for tier in tiers.TIERS:
        print(f"  {tier['label']:<15} {counts.get(tier['key'], 0)}")
    for reason, number in skipped.items():
        print(f"  left off ({reason}): {number}")


if __name__ == "__main__":
    main()
