"""Find menu, section, and platform links on a saved page.

Works offline on a saved HTML file. It does not fetch anything.
"""
from pathlib import Path
from urllib.parse import urljoin, urldefrag, urlparse

from bs4 import BeautifulSoup

import config


def _host_of(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def _host_matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def find_page_links(html_path, base_url: str):
    """Return (menu_links, section_links, platforms) from one saved page.

    Menu links look directly relevant to menus/allergens. Section links point to
    internal dining/food areas that may contain menus one level deeper.
    """
    soup = BeautifulSoup(Path(html_path).read_bytes(), "html.parser")
    base_host = _host_of(base_url)
    base_clean = urldefrag(base_url)[0].rstrip("/")

    menu_links = []
    section_links = []
    platforms = set()

    for a in soup.find_all("a", href=True):
        url = urldefrag(urljoin(base_url, a["href"].strip()))[0]
        if not url.startswith(("http://", "https://")):
            continue

        host = _host_of(url)
        platform = next(
            (name for domain, name in config.PLATFORMS.items() if _host_matches(host, domain)),
            None,
        )
        if platform:
            platforms.add(platform)
            continue
        if any(_host_matches(host, d) for d in config.SOCIAL_DOMAINS):
            continue
        if host != base_host or url.rstrip("/") == base_clean:
            continue

        text = a.get_text(" ", strip=True).lower()
        path = urlparse(url).path.lower()
        is_pdf = path.endswith(".pdf")
        looks_like_menu = any(word in text or word in path for word in config.MENU_WORDS)
        looks_like_section = any(
            word in text or word in path for word in config.SECTION_WORDS
        )

        if (looks_like_menu or is_pdf) and url not in menu_links:
            menu_links.append(url)
        elif looks_like_section and url not in section_links:
            section_links.append(url)

    return (
        menu_links[: config.MAX_LINKED_PAGES],
        section_links[: config.MAX_SECTION_LINKS],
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
