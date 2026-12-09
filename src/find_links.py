"""Find menu, section, and platform links on a saved page.

Works offline on a saved HTML file. It does not fetch anything.
"""
from pathlib import Path
import json
import re
from urllib.parse import (
    urljoin,
    urldefrag,
    urlparse,
    unquote,
    parse_qs,
)

from bs4 import BeautifulSoup

import config


def _host_of(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def _host_matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)

def _is_allergen_resource(text: str) -> bool:
    return bool(re.search(
        r"\ballergen[s]?\b|\ballerg(?:y|ies)\b",
        text,
        re.IGNORECASE,
    ))

def _find_script_links(soup):
    """Find allergen resource links in structured script data."""
    links = []

    for script in soup.find_all("script"):
        text = unquote(script.get_text())

        for match in re.finditer(r'\{[^{}]{1,2000}\}', text):
            try:
                item = json.loads(match.group())
            except (ValueError, TypeError):
                continue

            if not isinstance(item, dict):
                continue

            label = item.get("label", "")
            url = item.get("link") or item.get("url") or ""

            if not isinstance(label, str):
                continue

            if not isinstance(url, str):
                continue

            if url and _is_allergen_resource(
                label + " " + url
            ):
                links.append((label, url))

    return links


def find_page_links(html_path, base_url: str):
    """Discover menu, section, and allergen resource links."""
    soup = BeautifulSoup(
        Path(html_path).read_bytes(), "html.parser"
    )

    base_host = _host_of(base_url)
    base_clean = urldefrag(base_url)[0].rstrip("/")

    priority_links = []
    menu_links = []
    section_links = []
    platforms = set()

    candidates = [
        (a.get_text(" ", strip=True), a["href"], "anchor")
        for a in soup.find_all("a", href=True)
    ]

    # Discover allergen resources stored in scripts.
    candidates.extend(
        (label, url, "script")
        for label, url in _find_script_links(soup)
    )

    # Discover embedded menus.
    candidates.extend(
        (frame.get("title", ""), frame["src"], "iframe")
        for frame in soup.find_all("iframe", src=True)
    )

    for label, href, source in candidates:
        url = urldefrag(
            urljoin(base_url, href.strip())
        )[0]

        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            continue

        if not parsed.hostname or parsed.username or parsed.password:
            continue

        host = _host_of(url)
        text = label.lower()
        path = parsed.path.lower()
        query = parse_qs(parsed.query)

        if url.rstrip("/") == base_clean:
            continue

        if any(
            _host_matches(host, d)
            for d in config.SOCIAL_DOMAINS
        ):
            continue

        is_allergen = _is_allergen_resource(
            text + " " + path
        )

        is_order_menu = (
            path.rstrip("/") == "/s/order"
            or any(
                value.lower() == "true"
                for value in query.get("menu", [])
            )
        )

        # Explicitly supported embedded menu provider.
        is_embedded_menu = (
            source == "iframe"
            and host == "checkle.menu"
            and path.strip("/") != ""
        )

        # Support parent/child domains, such as
        # locations.papajohns.com and papajohns.com.
        related_host = (
            _host_matches(host, base_host)
            or _host_matches(base_host, host)
        )

        platform = next(
            (
                name
                for domain, name in config.PLATFORMS.items()
                if _host_matches(host, domain)
            ),
            None,
        )

        if platform:
            platforms.add(platform)
            continue

        # Do not follow unrelated external websites.
        if not related_host and not is_embedded_menu:
            continue

        if source == "iframe" and not is_embedded_menu:
            continue

        is_pdf = path.endswith(".pdf")

        looks_like_menu = any(
            word in text or word in path
            for word in config.MENU_WORDS
        )

        looks_like_section = any(
            word in text or word in path
            for word in config.SECTION_WORDS
        )

        if is_allergen or is_embedded_menu or is_order_menu:
            if url not in priority_links:
                priority_links.append(url)

        elif looks_like_menu or is_pdf:
            if url not in menu_links:
                menu_links.append(url)

        elif looks_like_section:
            if url not in section_links:
                section_links.append(url)

    # Prioritize allergen guides and embedded/full menus
    # before general food, drink, and FAQ pages.
    combined = list(dict.fromkeys(
        priority_links + menu_links
    ))

    return (
        combined[:config.MAX_LINKED_PAGES],
        section_links[:config.MAX_SECTION_LINKS],
        sorted(platforms),
    )


def find_menu_links(html_path, base_url: str):
    """Backward-compatible menu-link interface used by existing tests/tools."""
    menu_links, _section_links, platforms = find_page_links(html_path, base_url)
    return menu_links, platforms


def section_menu_urls(section_url: str) -> list[str]:
    """Build a small, predictable set of common menu paths under a section URL.

    This is deliberately bounded. It does not brute-force arbitrary URLs or
    guess paths outside the section's existing directory.
    """
    parsed = urlparse(section_url)
    base_path = parsed.path.rstrip("/")
    if not base_path:
        return []

    section_name = base_path.lower().split("/")[-1]
    if section_name == "restaurant":
        candidates = ["dinner", "brunch", "lunch", "menu"]
    elif section_name == "bakery":
        candidates = ["menu", "cakes", "catering"]
    else:
        candidates = ["menu", "dinner", "brunch", "lunch"]
    urls = []
    for suffix in candidates:
        path = f"{base_path}/{suffix}"
        urls.append(parsed._replace(path=path, params="", query="", fragment="").geturl())
    return urls
