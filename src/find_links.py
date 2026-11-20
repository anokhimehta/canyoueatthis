"""Find links on a saved page that probably lead to a menu or allergen page.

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


def find_menu_links(html_path, base_url: str):
    """Return (menu_links, platforms).

    menu_links: full URLs on the same website that look like menu or allergen pages
    platforms:  names of ordering and booking platforms the page links to
    """
    soup = BeautifulSoup(Path(html_path).read_bytes(), "html.parser")
    base_host = _host_of(base_url)
    base_clean = urldefrag(base_url)[0].rstrip("/")

    menu_links = []
    platforms = set()

    for a in soup.find_all("a", href=True):
        # Make the link a full URL and drop any #section part
        url = urldefrag(urljoin(base_url, a["href"].strip()))[0]
        if not url.startswith(("http://", "https://")):
            continue  # mailto:, tel:, javascript:, and so on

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
        if host != base_host:
            continue  # a different website, for example a sister bakery
        if url.rstrip("/") == base_clean:
            continue  # points back to the same page

        text = a.get_text(" ", strip=True).lower()
        path = urlparse(url).path.lower()
        looks_like_menu = any(word in text or word in path for word in config.MENU_WORDS)
        is_pdf = path.endswith(".pdf")

        if (looks_like_menu or is_pdf) and url not in menu_links:
            menu_links.append(url)

    return menu_links[: config.MAX_LINKED_PAGES], sorted(platforms)
