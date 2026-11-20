"""Turn a restaurant's saved pages into text and look for allergen language."""
import re
from pathlib import Path

from bs4 import BeautifulSoup

import config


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


def analyze_restaurant(camis: str, raw_dir: Path = config.RAW_DIR) -> dict:
    """Analyze every saved page for one restaurant."""
    folder = Path(raw_dir) / camis
    if not folder.is_dir():
        raise FileNotFoundError(f"No saved pages for {camis} in {raw_dir}")
    text, skipped = load_restaurant_text(folder)
    signals = find_signals(text)
    return {
        "camis": camis,
        "text_length": len(text),
        "signal_counts": {group: sum(hits.values()) for group, hits in signals.items()},
        "skipped_files": skipped,
    }
