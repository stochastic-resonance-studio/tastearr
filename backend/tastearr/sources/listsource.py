import re
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup

from tastearr.clients.flaresolverr import fetch_html
from tastearr.schemas import RawAlbum

_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

# Splits a combined "Artist <sep> Album" heading on the FIRST spaced dash. Music
# sites vary the glyph (em dash, en dash, hyphen), so all three are accepted;
# requiring surrounding whitespace avoids chopping hyphenated names ("Godspeed
# You! Black Emperor"). maxsplit=1 keeps any later dash inside the album title.
_TITLE_SEP_RE = re.compile(r"\s+[—–\-]\s+")

# A leading rank number in the heading text, e.g. "50 Album…" or "50. Album…".
_RANK_PREFIX_RE = re.compile(r"^\s*(\d+)[.):]?\s+")


@dataclass(frozen=True)
class ListSourceSpec:
    name: str
    label: str
    url_template: str          # contains "{year}"
    row_selector: str
    album_selector: str
    artist_selector: str | None = None
    # When set, artist AND album are split out of this one element's text via
    # _TITLE_SEP_RE — for sources that render "Artist – Album" in a single
    # heading with no isolating sub-elements. Overrides album/artist selectors.
    title_selector: str | None = None
    # Like title_selector but the row element ITSELF holds the combined text
    # (soupsieve's select_one only matches descendants, never the scope node), so
    # this splits row.get_text() directly. For "row is the heading" markup.
    title_self: bool = False
    # Title-split tuning (title_selector / title_self modes):
    #   title_sep       — literal separator instead of the dash regex, e.g. " by "
    #   title_album_first — heading reads "Album <sep> Artist" so swap the halves
    #   rank_prefix     — a leading integer in the heading IS the rank ("50 Album
    #                     by Artist"); strip it and use it (fixes countdown lists)
    title_sep: str | None = None
    title_album_first: bool = False
    rank_prefix: bool = False
    rank_mode: str = "positional"      # "positional" | "element"
    rank_selector: str | None = None
    score_selector: str | None = None
    needs_flaresolverr: bool = False
    # Multi-page lists: fetch base, then base + page_suffix for pages 2..pages,
    # concatenating. Best paired with element/prefix rank (authoritative across
    # pages); stops early on a 404 or the first empty page.
    pages: int = 1
    page_suffix: str = "/{page}/"


def _text(node) -> str:
    return node.get_text(strip=True) if node else ""


def _split_title(text: str, sep: str | None = None, album_first: bool = False) -> tuple[str, str]:
    if sep:
        # album_first ("Album <sep> Artist"): split on the LAST sep so a sep inside
        # the album title ("Surrounded by Time by Nubya Garcia") doesn't mis-split.
        idx = text.rfind(sep) if album_first else text.find(sep)
        a, b = (text[:idx].strip(), text[idx + len(sep):].strip()) if idx != -1 else (text.strip(), "")
    else:
        parts = _TITLE_SEP_RE.split(text, maxsplit=1)
        a, b = (parts[0].strip(), parts[1].strip()) if len(parts) == 2 else (text.strip(), "")
    return (b, a) if album_first else (a, b)


def parse_list_source(html: str, spec: ListSourceSpec) -> list[RawAlbum]:
    soup = BeautifulSoup(html, "lxml")
    out: list[RawAlbum] = []
    for row in soup.select(spec.row_selector):
        prefix_rank: int | None = None
        if spec.title_self or spec.title_selector:
            if spec.title_self:
                title = row.get_text(" ", strip=True)
            else:
                el = row.select_one(spec.title_selector)
                title = el.get_text(" ", strip=True) if el else ""
            if spec.rank_prefix:
                m = _RANK_PREFIX_RE.match(title)
                if m:
                    prefix_rank = int(m.group(1))
                    title = title[m.end():]
            artist, album = _split_title(title, spec.title_sep, spec.title_album_first)
        else:
            album = _text(row.select_one(spec.album_selector))
            if spec.artist_selector:
                artist = _text(row.select_one(spec.artist_selector))
            else:
                # No artist selector: artist is the row text with the album stripped.
                full = row.get_text(" ", strip=True)
                artist = full.replace(album, "", 1).strip().rstrip(":").strip() if album else ""
        if not artist or not album:
            continue

        if prefix_rank is not None:
            rank = prefix_rank
        elif spec.rank_mode == "element" and spec.rank_selector:
            # first digit run only, so "100." parses to 100 without gluing on any
            # later number in the node ("100. (up 5)" -> 100, not 1005)
            m = re.search(r"\d+", _text(row.select_one(spec.rank_selector)))
            rank = int(m.group()) if m else len(out) + 1
        else:
            rank = len(out) + 1

        score = None
        if spec.score_selector:
            try:
                score = float(_text(row.select_one(spec.score_selector)))
            except (ValueError, TypeError):
                score = None

        out.append(RawAlbum(source=spec.name, rank=rank, artist=artist,
                            album=album, score=score, genres=[]))
    return out


def _fetch_page(url: str, spec: ListSourceSpec, client: httpx.Client,
                flaresolverr_url: str) -> str | None:
    """Fetch one page's HTML, or None on a 404 (missing page/year)."""
    if spec.needs_flaresolverr:
        return fetch_html(url, flaresolverr_url, client)
    r = client.get(url, headers={"User-Agent": _UA}, timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.text


def fetch_list_source(year: int, spec: ListSourceSpec, client: httpx.Client,
                      flaresolverr_url: str) -> list[RawAlbum]:
    base = spec.url_template.format(year=year)
    albums: list[RawAlbum] = []
    for page in range(1, spec.pages + 1):
        url = base if page == 1 else base.rstrip("/") + spec.page_suffix.format(page=page)
        html = _fetch_page(url, spec, client, flaresolverr_url)
        if html is None:
            break                                  # 404 -> no (more) pages
        page_rows = parse_list_source(html, spec)
        if not page_rows and page > 1:
            break                                  # ran past the end of the list
        albums.extend(page_rows)
    for a in albums:
        a.year = year
    return albums
