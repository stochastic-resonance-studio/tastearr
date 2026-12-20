"""Canonicalize external URLs to the exact form MusicBrainz stores, for
/ws/2/url existence lookups. Mirrors the murdos userscripts' approach: extract
{type, id} and rebuild a fixed string (https, www, singular type, no slug/locale/query)."""
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

# Matches discogs release/master/artist/label URLs in any locale/host/slug/query variant.
_DISCOGS = re.compile(
    r"discogs\.com/(?:[a-z]{2}/)?(?:(?P<type>release|master|artist|label)s?)/(?:view/)?(?P<id>\d+)",
    re.IGNORECASE,
)

_BANDCAMP = re.compile(r"^https?://([\w-]+\.bandcamp\.com)/album/([\w-]+)", re.IGNORECASE)
_SPOTIFY = re.compile(r"open\.spotify\.com/(?:intl-[a-z]+/)?album/([A-Za-z0-9]+)", re.IGNORECASE)
_PROVIDER_HOSTS = ("discogs.com", "bandcamp.com", "open.spotify.com")


def discogs_url(kind: str, id: int) -> str:
    return f"https://www.discogs.com/{kind}/{id}"


def canonicalize_external_url(url: str) -> str | None:
    if not url:
        return None
    m = _DISCOGS.search(url)
    if m:
        return discogs_url(m.group("type").lower(), int(m.group("id")))
    m = _BANDCAMP.match(url)
    if m:
        return f"https://{m.group(1).lower()}/album/{m.group(2)}"
    m = _SPOTIFY.search(url)
    if m:
        return f"https://open.spotify.com/album/{m.group(1)}"
    return None


def extract_external_links(html: str) -> list[str]:
    """Return hrefs from `html` whose host is a known provider (discogs/bandcamp/
    spotify), deduped, capped at 25. Canonicalization is the caller's job."""
    soup = BeautifulSoup(html, "lxml")
    out: list[str] = []
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        host = urlparse(href).netloc.lower()
        if any(host == h or host.endswith("." + h) or host.endswith(h) for h in _PROVIDER_HOSTS):
            if href not in out:
                out.append(href)
        if len(out) >= 25:
            break
    return out
