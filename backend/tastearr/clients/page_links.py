"""Fetch a source detail page and return the canonical external URLs it links to
(Discogs/Bandcamp/Spotify), for the MB existence check. Best-effort: any failure
yields an empty list. Fetched via FlareSolverr (handles Cloudflare, arbitrary URLs)."""
import logging

from tastearr.clients.flaresolverr import fetch_html
from tastearr.clients.mb_urls import canonicalize_external_url, extract_external_links

_log = logging.getLogger("tastearr.pagelinks")


def fetch_page_links(detail_url: str, *, flaresolverr_url: str, client,
                     max_timeout_ms: int = 20000) -> list[str]:
    if not detail_url or not flaresolverr_url:
        return []
    try:
        html = fetch_html(detail_url, flaresolverr_url, client, max_timeout_ms=max_timeout_ms)
    except Exception as e:  # noqa: BLE001 — best-effort; a bad detail page is not fatal
        _log.info("detail-page fetch failed for %s: %s", detail_url, e)
        return []
    out: list[str] = []
    for href in extract_external_links(html):
        c = canonicalize_external_url(href)
        if c and c not in out:
            out.append(c)
    return out
