"""Bandcamp Daily best-of source.

Bandcamp Daily has no single ranked "album of the year" list — instead a year
hub (daily.bandcamp.com/best-of-<year>) links out to ~15-25 themed roundups
(genre lists, alphabetical chunks, "essential releases"). We ingest every album
across those roundups as UNRANKED entries: rank is the sentinel 9999 (never wins
pipeline's min-rank dedup) and score is None, exactly as list-only sources are
already handled. This is a firehose of independent coverage, not a ranking.
"""
import logging
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from tastearr.schemas import RawAlbum

_log = logging.getLogger(__name__)

_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

_UNRANKED = 9999  # RawAlbum.rank is a required int; sentinel means "unranked"
_MAX_ROUNDUPS = 40  # safety cap on sub-pages fetched per year


def parse_bandcamp(html: str) -> list[RawAlbum]:
    """Parse one Bandcamp Daily roundup page into unranked RawAlbums.

    Each album is an <h3> holding an <a data-clickthrough="true"> (the album
    title); the artist is the text before the <br> inside that same <h3>.
    """
    soup = BeautifulSoup(html, "lxml")
    out: list[RawAlbum] = []
    for h3 in soup.find_all("h3"):
        link = h3.find("a", attrs={"data-clickthrough": "true"})
        if not link:
            continue
        album = link.get_text(strip=True)
        artist_parts = []
        for node in h3.contents:
            if getattr(node, "name", None) == "br":
                break
            artist_parts.append(node.get_text() if hasattr(node, "get_text") else str(node))
        artist = "".join(artist_parts).strip()
        if not artist or not album:
            continue
        out.append(RawAlbum(source="bandcamp", rank=_UNRANKED, artist=artist,
                            album=album, score=None, genres=[]))
    return out


_HOST = "daily.bandcamp.com"


def _roundup_links(hub_html: str, year: int) -> list[str]:
    """Canonical daily.bandcamp.com URLs of the sub-roundups linked from the hub.

    Resolves relative/protocol-relative/absolute hrefs against the hub base, then
    keeps only same-host links whose path is a sub-roundup (prefix + a non-empty
    slug) — never the hub itself and never a cross-host link.
    """
    soup = BeautifulSoup(hub_html, "lxml")
    base = f"https://{_HOST}/best-of-{year}"
    prefix = f"/best-of-{year}/"
    seen: dict[str, None] = {}  # ordered de-dup
    for a in soup.find_all("a", href=True):
        p = urlparse(urljoin(base, a["href"]))
        if p.netloc == _HOST and p.path.startswith(prefix) and len(p.path) > len(prefix):
            seen.setdefault(f"https://{_HOST}{p.path}", None)
    return list(seen)


def fetch_bandcamp(year: int, client: httpx.Client) -> list[RawAlbum]:
    hub_url = f"https://daily.bandcamp.com/best-of-{year}"
    r = client.get(hub_url, headers={"User-Agent": _UA}, timeout=30, follow_redirects=True)
    if r.status_code == 404:
        return []
    r.raise_for_status()

    albums: list[RawAlbum] = []
    seen: set[tuple[str, str]] = set()
    for url in _roundup_links(r.text, year)[:_MAX_ROUNDUPS]:
        try:
            rr = client.get(url, headers={"User-Agent": _UA}, timeout=30, follow_redirects=True)
            rr.raise_for_status()
        except Exception as e:  # noqa: BLE001 — one bad roundup must not sink the rest
            _log.warning("bandcamp roundup %s failed: %s", url, e)
            continue
        for a in parse_bandcamp(rr.text):
            key = (a.artist.lower(), a.album.lower())
            if key in seen:
                continue
            seen.add(key)
            a.year = year
            albums.append(a)
    return albums
