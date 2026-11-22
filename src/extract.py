"""Turn a restaurant's saved pages into text and look for allergen language."""

import hashlib
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader

import config


def normalize_text(text: str) -> str:
    """Normalize whitespace so equivalent extracted text hashes consistently."""
    return re.sub(r"\s+", " ", text).strip()


def visible_text(html_path: Path) -> str:
    """Readable text from one saved HTML page, without scripts and styles."""
    soup = BeautifulSoup(Path(html_path).read_bytes(), "html.parser")

    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    return normalize_text(soup.get_text(separator=" "))


def pdf_text(pdf_path: Path) -> str:
    """Extract readable text from every page of a PDF."""
    reader = PdfReader(str(pdf_path))

    page_text = [
        page.extract_text() or ""
        for page in reader.pages
    ]

    return normalize_text(" ".join(page_text))


def extract_file_text(path: Path) -> str:
    """Extract text from a supported file type."""
    path = Path(path)

    if path.suffix.lower() == ".html":
        return visible_text(path)

    if path.suffix.lower() == ".pdf":
        return pdf_text(path)

    raise ValueError(f"Unsupported file type: {path.suffix}")


def load_restaurant_text(folder: Path) -> tuple:
    """Return (all extracted text, names of files we could not read)."""
    texts = []
    skipped = []

    for path in sorted(Path(folder).iterdir()):
        if not path.is_file():
            continue

        if path.suffix.lower() not in {".html", ".pdf"}:
            skipped.append(path.name)
            continue

        try:
            text = extract_file_text(path)

            # An empty PDF may be scanned, image-based, or otherwise
            # unreadable by text extraction. Keep it visible as a finding.
            if path.suffix.lower() == ".pdf" and not text:
                skipped.append(path.name)
                continue

            texts.append(text)

        except Exception as exc:
            print(f"Could not extract {path.name}: {exc}")
            skipped.append(path.name)

    return " ".join(texts), skipped


def find_signals(text: str) -> dict:
    """Count pattern matches per signal group: {group: {pattern: count}}."""
    results = {}

    for group, patterns in config.SIGNAL_PATTERNS.items():
        hits = {}

        for pattern in patterns:
            flags = (
                0
                if pattern in config.CASE_SENSITIVE_PATTERNS
                else re.IGNORECASE
            )
            count = len(re.findall(pattern, text, flags=flags))

            if count:
                hits[pattern] = count

        results[group] = hits

    return results


def analyze_page(path: Path, page_metadata: dict = None) -> dict:
    """Analyze one HTML or PDF file and return its metadata and signals."""
    path = Path(path)
    text = extract_file_text(path)
    signals = find_signals(text)

    # Generate a fingerprint of the normalized extracted text.
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

    metadata = page_metadata or {}

    return {
        "file": path.name,
        "format": path.suffix.lower().lstrip("."),
        "url": metadata.get("url"),
        "discovery_method": metadata.get("discovery_method"),
        "text_length": len(text),
        "content_hash": content_hash,
        "duplicate_of": None,
        "signal_counts": {
            group: sum(hits.values())
            for group, hits in signals.items()
        },
        "signals": signals,
    }


def analyze_restaurant(camis: str, raw_dir: Path = config.RAW_DIR) -> dict:
    """Analyze saved HTML and PDF files and identify duplicate content."""
    folder = Path(raw_dir) / camis

    if not folder.is_dir():
        raise FileNotFoundError(f"No saved pages for {camis} in {raw_dir}")

    text, skipped = load_restaurant_text(folder)

    # Load crawl metadata to match each saved file with its URL.
    outcome_file = config.OUTCOMES_DIR / f"{camis}.json"
    page_metadata = {}

    if outcome_file.exists():
        record = json.loads(outcome_file.read_text(encoding="utf-8"))
        page_metadata = {
            page["file"]: page
            for page in record.get("pages", [])
            if page.get("file")
        }

    # Analyze every supported file that was successfully extracted.
    skipped_set = set(skipped)

    files = [
        path
        for path in sorted(folder.iterdir())
        if path.is_file()
        and path.suffix.lower() in {".html", ".pdf"}
        and path.name not in skipped_set
    ]

    pages = [
        analyze_page(path, page_metadata.get(path.name))
        for path in files
    ]

    # Identify duplicate extracted content across HTML and PDF files.
    seen_hashes = {}

    for page in pages:
        content_hash = page["content_hash"]

        if content_hash in seen_hashes:
            page["duplicate_of"] = seen_hashes[content_hash]
        else:
            seen_hashes[content_hash] = page["file"]

    # Only count unique files in restaurant-wide aggregate statistics.
    unique_pages = [
        page for page in pages
        if page["duplicate_of"] is None
    ]

    signal_counts = {}

    for page in unique_pages:
        for group, count in page["signal_counts"].items():
            signal_counts[group] = signal_counts.get(group, 0) + count

    return {
        "camis": camis,
        "text_length": len(text),
        "unique_text_length": sum(
            page["text_length"] for page in unique_pages
        ),
        "signal_counts": signal_counts,
        "pages": pages,
        "unique_page_count": len(unique_pages),
        "duplicate_page_count": len(pages) - len(unique_pages),
        "skipped_files": skipped,
    }


def format_report(result: dict) -> str:
    """Format restaurant analysis into a readable file-by-file report."""
    lines = [
        f"Restaurant: {result['camis']}",
        f"Total extracted text: {result['text_length']} characters",
        f"Unique extracted text: {result['unique_text_length']} characters",
        f"Unique pages: {result['unique_page_count']}",
        f"Duplicate pages: {result['duplicate_page_count']}",
        "",
    ]

    for page in result["pages"]:
        counts = page["signal_counts"]

        allergy_count = counts.get("generic_disclaimer", 0)
        allergen_count = counts.get("named_allergens", 0)

        lines.extend([
            page["file"],
            f"  Format: {page['format']}",
            f"  URL: {page.get('url') or 'Unknown'}",
            f"  Discovery method: {page.get('discovery_method') or 'Unknown'}",
            f"  Text length: {page['text_length']} characters",
            f"  Mentions allergies / tells you to ask staff: "
            f"{'YES' if allergy_count else 'NO'} ({allergy_count} matches)",
            f"  Names specific allergens: "
            f"{'YES' if allergen_count else 'NO'} ({allergen_count} matches)",
        ])

        if page["duplicate_of"]:
            lines.append(
                f"  Duplicate content: YES (same as {page['duplicate_of']})"
            )
        else:
            lines.append("  Duplicate content: NO")

        lines.append("")

    if result["skipped_files"]:
        lines.append("Skipped files:")
        lines.extend(f"  - {name}" for name in result["skipped_files"])

    return "\n".join(lines)
