"""Turn a restaurant's saved pages into text and look for allergen language."""
import re
from pathlib import Path

from bs4 import BeautifulSoup

import config
import json


def visible_text(html_path) -> str:
    """Readable text from one saved HTML page, without scripts and styles."""
    soup = BeautifulSoup(Path(html_path).read_bytes(), "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator=" ")
    return re.sub(r"\s+", " ", text).strip()


def load_restaurant_text(folder) -> tuple:
    """Return (all page text joined together, names of files we could not read).

    Only HTML is read for now. PDFs and other files are listed as skipped, so
    "menu is a PDF" shows up as a finding instead of silently becoming "no info".
    """
    texts, skipped = [], []
    for path in sorted(Path(folder).iterdir()):
        if path.suffix == ".html":
            texts.append(visible_text(path))
        elif path.is_file():
            skipped.append(path.name)
    return " ".join(texts), skipped


def find_signals(text: str) -> dict:
    """Count pattern matches per signal group: {group: {pattern: count}}."""
    results = {}
    for group, patterns in config.SIGNAL_PATTERNS.items():
        hits = {}
        for pattern in patterns:
            flags = 0 if pattern in config.CASE_SENSITIVE_PATTERNS else re.IGNORECASE
            count = len(re.findall(pattern, text, flags=flags))
            if count:
                hits[pattern] = count
        results[group] = hits
    return results
def analyze_page(html_path: Path, page_metadata: dict = None) -> dict:
    """Analyze one HTML page and return its metadata and allergen signals."""

    text = visible_text(html_path)
    signals = find_signals(text)

    metadata = page_metadata or {}

    return {
        "file": Path(html_path).name,
        "url": metadata.get("url"),
        "discovery_method": metadata.get("discovery_method"),
        "text_length": len(text),
        "signal_counts": {
            group: sum(hits.values())
            for group, hits in signals.items()
        },
        "signals": signals,
    }

def analyze_restaurant(camis: str, raw_dir: Path = config.RAW_DIR) -> dict:
    """Analyze every saved page for one restaurant."""
    folder = Path(raw_dir) / camis
    if not folder.is_dir():
        raise FileNotFoundError(f"No saved pages for {camis} in {raw_dir}")

    text, skipped = load_restaurant_text(folder)
    signals = find_signals(text)

    # Load the crawl record so each HTML file can be matched to its URL.
    outcome_file = config.OUTCOMES_DIR / f"{camis}.json"
    page_metadata = {}

    if outcome_file.exists():
        record = json.loads(outcome_file.read_text(encoding="utf-8"))
        page_metadata = {
            page["file"]: page
            for page in record["pages"]
            if page.get("file")
        }

    pages = [
        analyze_page(path, page_metadata.get(path.name))
        for path in sorted(folder.glob("*.html"))
    ]

    return {
        "camis": camis,
        "text_length": len(text),
        "signal_counts": {
            group: sum(hits.values())
            for group, hits in signals.items()
        },
        "pages": pages,
        "skipped_files": skipped,
    }


def format_report(result: dict) -> str:
    """Format restaurant analysis into a readable page-by-page report."""

    lines = [
        f"Restaurant: {result['camis']}",
        f"Total extracted text: {result['text_length']} characters",
        "",
    ]

    for page in result["pages"]:
        counts = page["signal_counts"]

        allergy_count = counts.get("generic_disclaimer", 0)
        allergen_count = counts.get("named_allergens", 0)

        lines.extend([
            page["file"],
            f"  URL: {page.get('url') or 'Unknown'}",
            f"  Discovery method: {page.get('discovery_method') or 'Unknown'}",
            f"  Text length: {page['text_length']} characters",
            f"  Mentions allergies / tells you to ask staff: "
            f"{'YES' if allergy_count else 'NO'} ({allergy_count} matches)",
            f"  Names specific allergens: "
            f"{'YES' if allergen_count else 'NO'} ({allergen_count} matches)",
            "",
        ])

    if result["skipped_files"]:
        lines.append("Skipped files:")
        lines.extend(f"  - {name}" for name in result["skipped_files"])

    return "\n".join(lines)
