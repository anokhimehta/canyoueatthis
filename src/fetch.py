"""Polite page downloading: checks robots.txt and reports a plain status label."""
from functools import lru_cache
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

import config


def _result(status, content_type=None, content=None) -> dict:
    return {"status": status, "content_type": content_type, "content": content}


@lru_cache(maxsize=None)
def _robots_parser(origin: str):
    """Read a site's robots.txt once and reuse it. Returns None if it cannot be read."""
    try:
        resp = requests.get(
            f"{origin}/robots.txt",
            headers={"User-Agent": config.USER_AGENT},
            timeout=config.TIMEOUT_SECONDS,
        )
    except requests.RequestException:
        return None

    parser = RobotFileParser()
    if resp.status_code in (401, 403):
        parser.disallow_all = True   # the site refuses access to its robots.txt: stay out
    elif resp.status_code == 200:
        parser.parse(resp.text.splitlines())
    else:
        return None                  # no usable robots.txt: treated as allowed
    return parser


def allowed_by_robots(url: str) -> bool:
    parts = urlparse(url)
    parser = _robots_parser(f"{parts.scheme}://{parts.netloc}")
    if parser is None:
        return True  # robots.txt unreadable; decide with your partner if this should be stricter
    return parser.can_fetch(config.USER_AGENT, url)


def fetch_page(url: str) -> dict:
    """Download one URL and return {"status", "content_type", "content"}.

    status is "ok", "blocked_by_robots", "site_broken", or "http_<code>".
    content is the raw bytes, or None when the download failed.
    """
    if not allowed_by_robots(url):
        return _result("blocked_by_robots")
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": config.USER_AGENT},
            timeout=config.TIMEOUT_SECONDS,
        )
    except requests.RequestException:
        return _result("site_broken")
    if resp.status_code != 200:
        return _result(f"http_{resp.status_code}")
    return _result("ok", resp.headers.get("Content-Type", ""), resp.content)
