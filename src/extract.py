"""Turn a restaurant's saved pages into text and look for allergen language."""

import hashlib
import json
import logging
import re
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader

import config

from database import (
    get_latest_completed_crawl,
    start_extraction,
    complete_extraction,
    fail_extraction,
)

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
            logging.getLogger("extract").warning("Could not extract %s: %s", path.name, exc)
            skipped.append(path.name)

    return " ".join(texts), skipped


def exclude_ambiguous_ingredients(text: str) -> str:
    """Mask misleading ingredient words without removing nearby allergens."""
    chars = list(text)
    for pattern in config.INGREDIENT_EXCLUSIONS:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE):
            start, end = match.span("exclude")
            chars[start:end] = " " * (end - start)
    return "".join(chars)


def find_signals(text: str) -> dict:
    """Count pattern matches per signal group: {group: {pattern: count}}."""
    results = {}
    ingredient_text = exclude_ambiguous_ingredients(text)
    tag_counts = find_parenthesized_dietary_tags(text)

    for group, patterns in config.SIGNAL_PATTERNS.items():
        hits = {}
        search_text = (
            ingredient_text
            if group in {"named_allergens", "allergen_disclosure", "cross_contact"}
            else text
        )

        for pattern in patterns:
            flags = (
                0
                if pattern in config.CASE_SENSITIVE_PATTERNS
                else re.IGNORECASE
            )
            count = len(re.findall(pattern, search_text, flags=flags))
            if count:
                hits[pattern] = count

        if tag_counts.get(group, 0):
            hits[config.PARENTHESIZED_DIETARY_TAGS] = tag_counts[group]

        results[group] = hits

    return results


def find_parenthesized_dietary_tags(text: str) -> dict:
    """Classify additional parenthesized tags without counting uppercase tags twice."""
    counts = {"allergen_labels": 0, "dietary_labels": 0}

    for match in re.finditer(
        config.PARENTHESIZED_DIETARY_TAGS, text, flags=re.IGNORECASE
    ):
        tags = re.findall(
            config.LABEL_TAG + r"\b", match.group(), flags=re.IGNORECASE
        )
        for tag in tags:
            if tag in {"GF", "DF", "V"}:
                continue
            if re.fullmatch(config.ALLERGEN_TAG, tag, flags=re.IGNORECASE):
                counts["allergen_labels"] += 1
            elif re.fullmatch(config.DIETARY_TAG, tag, flags=re.IGNORECASE):
                counts["dietary_labels"] += 1

    return counts


def analyze_page(
    path: Path,
    page_metadata: dict = None,
    text: str | None = None,
) -> dict:
    """Analyze one HTML or PDF file and return its metadata and signals."""
    path = Path(path)
    if text is None:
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


def analyze_restaurant(camis: str, raw_dir: Path = config.RAW_DIR, outcomes_dir: Path = config.OUTCOMES_DIR,) -> dict:
    """Analyze saved HTML and PDF files and identify duplicate content."""
    folder = Path(raw_dir) / camis

    if not folder.is_dir():
        raise FileNotFoundError(f"No saved pages for {camis} in {raw_dir}")

    # Load crawl metadata to match each saved file with its URL.
    outcome_file = Path(outcomes_dir) / f"{camis}.json"
    page_metadata = {}

    if outcome_file.exists():
        record = json.loads(outcome_file.read_text(encoding="utf-8"))
        page_metadata = {
            page["file"]: page
            for page in record.get("pages", [])
            if page.get("file")
        }

    # Extract and analyze each supported file only once.
    texts = []
    skipped = []
    pages = []

    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue

        if path.suffix.lower() not in {".html", ".pdf"}:
            skipped.append(path.name)
            continue

        try:
            page_text = extract_file_text(path)
        except Exception as exc:
            print(f"Could not extract {path.name}: {exc}")
            skipped.append(path.name)
            continue

        if path.suffix.lower() == ".pdf" and not page_text:
            skipped.append(path.name)
            continue

        texts.append(page_text)
        pages.append(
            analyze_page(path, page_metadata.get(path.name), text=page_text)
        )

    text = " ".join(texts)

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

    signal_counts = {
        group: 0
        for group in config.SIGNAL_PATTERNS
    }

    for page in unique_pages:
        for group, count in page["signal_counts"].items():
            signal_counts[group] += count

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

def extract_with_persistence(
    camis: str,
    *,
    run_id: str = config.RUN_ID,
    detector_version: str = config.DETECTOR_VERSION,
    db_path: Path = config.DATABASE_PATH,
    raw_dir: Path = config.RAW_DIR,
    outcomes_dir: Path = config.OUTCOMES_DIR,
) -> dict | None:
    """Analyze and persist results from a completed crawl."""

    crawl = get_latest_completed_crawl(
        camis,
        run_id=run_id,
        db_path=db_path,
    )

    if crawl is None:
        return None

    crawl_id = crawl["crawl_id"]

    extraction_id = start_extraction(
        crawl_id,
        detector_version=detector_version,
        db_path=db_path,
    )

    try:
        record = json.loads(crawl["metadata_json"])

        saved_files = [
            page["file"]
            for page in record["pages"]
            if page.get("file")
        ]

        status = "completed"
        reason = None

        if not saved_files:
            status = "not_evaluated"
            reason = crawl["outcome"]

            result = {
                "camis": camis,
                "text_length": 0,
                "unique_text_length": 0,
                "signal_counts": {},
                "pages": [],
                "unique_page_count": 0,
                "duplicate_page_count": 0,
                "skipped_files": [],
            }

        else:
            attempt_raw_dir = Path(raw_dir) / crawl_id
            attempt_outcomes_dir = Path(outcomes_dir) / crawl_id

            for filename in saved_files:
                path = attempt_raw_dir / camis / filename

                if not path.is_file():
                    raise FileNotFoundError(
                        f"Missing saved crawl file: {path}"
                    )

            result = analyze_restaurant(
                camis,
                raw_dir=attempt_raw_dir,
                outcomes_dir=attempt_outcomes_dir,
            )

            if result["unique_text_length"] == 0:
                status = "not_evaluated"
                reason = "no_readable_text"

        result.update({
            "crawl_id": crawl_id,
            "extraction_id": extraction_id,
            "run_id": run_id,
            "detector_version": detector_version,
            "status": status,
            "reason": reason,
            "crawl_outcome": crawl["outcome"],
            "menu_discovery_status": crawl["menu_discovery_status"],
        })

        complete_extraction(
            extraction_id,
            result,
            db_path=db_path,
            status=status,
        )

    except Exception as error:
        fail_extraction(
            extraction_id,
            error,
            db_path=db_path,
        )
        raise

    return result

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
        lines.extend([
            page["file"],
            f"  Format: {page['format']}",
            f"  URL: {page.get('url') or 'Unknown'}",
            f"  Discovery method: {page.get('discovery_method') or 'Unknown'}",
            f"  Text length: {page['text_length']} characters",
        ])

        for group, label in config.SIGNAL_LABELS.items():
            count = page["signal_counts"].get(group, 0)
            lines.append(
                f"  {label}: {'YES' if count else 'NO'} ({count} matches)"
            )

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