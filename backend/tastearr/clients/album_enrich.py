"""Look up an album's tracklist + cover art on iTunes, then Deezer, then Discogs.

Used to enrich the MusicBrainz seed for albums missing from MB. Keyless/no-auth.
A strict artist+album match guard prevents seeding a wrong tracklist; any failure
or weak match returns None (the caller then seeds basic info only).
"""
import logging
import re
from functools import partial

import httpx

from tastearr.clients.mb_urls import discogs_url
from tastearr.normalize import normalize_name, strip_edition
from tastearr.schemas import DiscogsHit, EnrichTrack, Enrichment

# Words that only join collaborators/features — dropped before matching so a
# stored "A & B" (or "A feat. B") matches a provider's "A, B" / "A / B".
_JOIN_WORDS = re.compile(r"\b(and|feat|featuring|ft|with|vs|versus)\b")

# Apostrophes (straight, curly, backtick, modifier-letter). Providers index
# contractions with the apostrophe DELETED ("God's" -> "gods", "Don't" -> "dont"),
# so we delete rather than reduce to a space (which would leave a junk "s"/"t" token
# that misses the search index — the God's Pee / 'Allelujah miss).
_APOS = re.compile(r"[’‘'`ʼ]")

# A trailing format/type badge scrapers append to titles. Two shapes: glued
# uppercase after a lowercase letter ("Fresia MagdalenaEP" — must be uppercase so
# "Sleep" is untouched), or space/dash separated ("Foo EP", "Bar - Single").
_GLUED_FORMAT = re.compile(r"(?<=[a-z])(EP|LP)$")
_SEP_FORMAT = re.compile(r"[\s\-]+(EP|LP|Single|Mixtape|Demo)\.?$", re.IGNORECASE)


def _strip_format(title: str) -> str:
    t = _GLUED_FORMAT.sub("", title.strip())
    t = _SEP_FORMAT.sub("", t)
    return t.strip()

_log = logging.getLogger("tastearr.enrich")

_ITUNES_SEARCH = "https://itunes.apple.com/search"
_ITUNES_LOOKUP = "https://itunes.apple.com/lookup"
_DEEZER_SEARCH = "https://api.deezer.com/search/album"
_DEEZER_ALBUM = "https://api.deezer.com/album/{id}"
USER_AGENT = "Tastearr/1.0 (+https://github.com/tastearr)"
_DISCOGS_SEARCH = "https://api.discogs.com/database/search"
_DISCOGS_RELEASE = "https://api.discogs.com/releases/{id}"
_DISCOGS_MASTER = "https://api.discogs.com/masters/{id}"


def _loose(s: str) -> str:
    """Normalize aggressively for enrichment matching: accent/case-fold + edition
    strip (via normalize_name), drop collaborator join words, then reduce every
    run of punctuation/separators to a single space. So `Lee "Scratch" Perry &
    Mouse On Mars` and `Lee Scratch Perry / Mouse On Mars` compare equal."""
    s = normalize_name(s)
    s = _JOIN_WORDS.sub(" ", s)
    s = _APOS.sub("", s)                       # God's -> gods, Don't -> dont
    s = re.sub(r"\W+", " ", s, flags=re.UNICODE)
    return " ".join(s.split())


def titles_agree(a: str, b: str) -> bool:
    """True if two album titles loosely refer to the same release: equal after
    aggressive normalization (edition/format/punctuation folded), or one's token
    set is a subset of the other's. Used to confirm a loose Discogs match against
    the title of the MB record it resolves to before trusting it for dedup."""
    la, lb = _loose(_strip_format(a)), _loose(_strip_format(b))
    if not la or not lb:
        return False
    if la == lb:
        return True
    ta, tb = set(la.split()), set(lb.split())
    return ta <= tb or tb <= ta


def _strip_paren(name: str) -> str:
    # Discogs disambiguates same-named artists with a trailing "(N)": "Navy Blue (5)".
    return re.sub(r"\s*\(\d+\)\s*$", "", name).strip()


def _matches(q_artist: str, q_album: str, hit_artist: str, hit_album: str) -> bool:
    return (_loose(q_artist) == _loose(hit_artist)
            and _loose(_strip_format(q_album)) == _loose(_strip_format(hit_album)))


def _tokens(s: str) -> set[str]:
    return set(_loose(s).split())


def _subset_match(q_artist: str, q_album: str, hit_artist: str, hit_album: str) -> bool:
    """Looser guard for mangled scraper input (e.g. artist/album split on the
    album's internal colon): every token of the authoritative hit's artist+title
    must appear somewhere in the scraped artist+album text."""
    hit = _tokens(hit_artist) | _tokens(_strip_format(hit_album))
    q = _tokens(q_artist) | _tokens(_strip_format(q_album))
    return len(hit) >= 3 and hit <= q


def _itunes(client: httpx.Client, artist: str, album: str) -> Enrichment | None:
    r = client.get(_ITUNES_SEARCH, params={"term": f"{artist} {_strip_format(album)}",
                                            "entity": "album", "limit": 25})
    r.raise_for_status()
    hit = next((a for a in r.json().get("results", [])
                if _matches(artist, album, a.get("artistName", ""), a.get("collectionName", ""))), None)
    if not hit:
        return None
    lk = client.get(_ITUNES_LOOKUP, params={"id": hit["collectionId"], "entity": "song"})
    lk.raise_for_status()
    tracks = []
    for s in lk.json().get("results", []):
        if s.get("wrapperType") != "track":
            continue
        name = s.get("trackName")
        if not name:
            continue
        tracks.append(EnrichTrack(position=s.get("trackNumber") or (len(tracks) + 1),
                                  title=name, length_ms=s.get("trackTimeMillis"),
                                  disc=s.get("discNumber") or 1))
    cover = (hit.get("artworkUrl100") or "").replace("100x100bb", "1200x1200bb") or None
    return Enrichment(source="itunes", artist=hit["artistName"],
                      album=hit["collectionName"], cover_url=cover, tracks=tracks)


def _deezer(client: httpx.Client, artist: str, album: str) -> Enrichment | None:
    r = client.get(_DEEZER_SEARCH, params={"q": f'artist:"{artist}" album:"{_strip_format(album)}"'})
    r.raise_for_status()
    hit = next((a for a in r.json().get("data", [])
                if _matches(artist, album, a.get("artist", {}).get("name", ""), a.get("title", ""))), None)
    if not hit:
        return None
    al = client.get(_DEEZER_ALBUM.format(id=hit["id"]))
    al.raise_for_status()
    tracks = []
    for i, s in enumerate(al.json().get("tracks", {}).get("data", [])):
        title = s.get("title")
        if not title:
            continue
        dur = s.get("duration")
        tracks.append(EnrichTrack(position=s.get("track_position") or (i + 1), title=title,
                                  length_ms=(dur * 1000 if dur else None),
                                  disc=s.get("disk_number") or 1))
    return Enrichment(source="deezer", artist=hit.get("artist", {}).get("name", artist),
                      album=hit["title"], cover_url=hit.get("cover_xl"), tracks=tracks)


def deezer_album_id(artist: str, album: str, *, client: httpx.Client | None = None) -> int | None:
    """Best-effort: resolve an album to its Deezer album id via the public,
    no-auth Deezer search. Returns None on empty input, no match, or any error —
    callers persist None rather than failing."""
    if not artist or not album:
        return None
    owns = client is None
    c = client or httpx.Client(timeout=10)
    try:
        r = c.get(_DEEZER_SEARCH, params={"q": f'artist:"{artist}" album:"{_strip_format(album)}"'})
        r.raise_for_status()
        hit = next((a for a in r.json().get("data", [])
                    if _matches(artist, album, a.get("artist", {}).get("name", ""), a.get("title", ""))), None)
        return int(hit["id"]) if hit else None
    except Exception:  # noqa: BLE001 — best-effort, never propagate
        return None
    finally:
        if owns:
            c.close()


def _parse_duration(s: str | None) -> int | None:
    if not s:
        return None
    try:
        nums = [int(p) for p in s.split(":")]
    except ValueError:
        return None
    if len(nums) == 2:
        return (nums[0] * 60 + nums[1]) * 1000
    if len(nums) == 3:
        return (nums[0] * 3600 + nums[1] * 60 + nums[2]) * 1000
    return None


def _discogs_detail_to_enrichment(artist, album, data, search_hit, guard) -> Enrichment | None:
    """Guard a Discogs release/master detail (same shape) and map it to an
    Enrichment, or None on mismatch / no tracks. Releases and masters both carry
    `artists`, `title`, `images`, and a `tracklist` of `{type_, title, duration}`."""
    artists = data.get("artists") or []
    # Canonical artist name — what we seed into MB. But Discogs also records the
    # "artist name variation" (anv) actually credited on this pressing, which is
    # often what a scraper captured (e.g. "God's Pee" for Godspeed You! Black
    # Emperor). Accept a guard match on EITHER so the credited-as case is found.
    hit_artist = ", ".join(_strip_paren(a.get("name", "")) for a in artists)
    credited = ", ".join(_strip_paren(a.get("anv") or a.get("name", "")) for a in artists)
    hit_album = data.get("title", "")
    if not (guard(artist, album, hit_artist, hit_album)
            or (credited != hit_artist and guard(artist, album, credited, hit_album))):
        return None
    tracks = []
    for t in data.get("tracklist") or []:
        if t.get("type_") != "track":
            continue
        title = t.get("title")
        if not title:
            continue
        tracks.append(EnrichTrack(position=len(tracks) + 1, title=title,
                                  length_ms=_parse_duration(t.get("duration")), disc=1))
    if not tracks:
        return None
    cover = (data.get("images") or [{}])[0].get("uri") or search_hit.get("cover_image") or None
    rid = search_hit.get("id") if search_hit.get("type") == "release" else None
    mid = data.get("master_id") or (search_hit.get("id") if search_hit.get("type") == "master" else None)
    return Enrichment(source="discogs", artist=hit_artist, album=hit_album,
                      cover_url=cover, tracks=tracks,
                      discogs_release_id=rid, discogs_master_id=mid,
                      discogs_via_subset=(guard is _subset_match))


def _discogs_scan(client, artist, album, search_params, detail_url, tok, headers, guard) -> Enrichment | None:
    r = client.get(_DISCOGS_SEARCH, params={**search_params, "per_page": 5, **tok}, headers=headers)
    r.raise_for_status()
    typ = search_params.get("type")
    results = [x for x in r.json().get("results", []) if x.get("type") == typ]
    for hit in results[:3]:  # the top hit can be a wrong edition/pressing — scan a few
        d = client.get(detail_url.format(id=hit["id"]), params=tok, headers=headers)
        d.raise_for_status()
        enr = _discogs_detail_to_enrichment(artist, album, d.json(), hit, guard)
        if enr:
            return enr
    return None


def _discogs(client: httpx.Client, artist: str, album: str, *, token: str | None = None) -> Enrichment | None:
    headers = {"User-Agent": USER_AGENT}
    tok = {"token": token} if token else {}
    clean = _strip_format(album)  # drop a scraper's trailing "EP"/"LP" so search hits
    # Phase A: precise field search — releases, then masters (canonical album entry).
    for typ, url in (("release", _DISCOGS_RELEASE), ("master", _DISCOGS_MASTER)):
        enr = _discogs_scan(client, artist, album,
                            {"artist": artist, "release_title": clean, "type": typ},
                            url, tok, headers, _matches)
        if enr:
            return enr
    # Phase B: mangled artist/album split (e.g. split on the album's internal colon).
    # The real content sits at the FRONT of the scraped string; trailing junk makes
    # Discogs' AND-ish q= search return nothing, so retry with progressively fewer
    # leading tokens. The subset guard still checks against the FULL scraped text, so
    # trimming only the query is safe. Search on cleaned tokens (raw ":"/"/"/"!"
    # derail q=).
    toks = f"{_loose(artist)} {_loose(_strip_format(album))}".split()
    seen_q: set[str] = set()
    for k in (len(toks), 6, 4):
        q = " ".join(toks[:max(k, 1)])
        if not q or q in seen_q:
            continue
        seen_q.add(q)
        enr = _discogs_scan(client, artist, album,
                            {"q": q, "type": "release"},
                            _DISCOGS_RELEASE, tok, headers, _subset_match)
        if enr:
            return enr
    return None


def _parse_discogs_title(title: str) -> tuple[str, str]:
    """Discogs search hits title as 'Artist - Album'. Split on the first ' - ' and
    strip the ANV '*' marker and '(N)' same-name disambiguator from the artist."""
    art, _, alb = title.partition(" - ")
    return _strip_paren(art.replace("*", "").strip()), alb.strip()


def _hit_plausible(q_artist: str, q_album: str, hit_artist: str, hit_album: str) -> bool:
    """Guard against a wildly-wrong top hit: the hit's combined artist+album tokens
    must overlap the query's by >=60%, or the album titles must loosely agree."""
    q = _tokens(q_artist) | _tokens(_strip_format(q_album))
    h = _tokens(hit_artist) | _tokens(_strip_format(hit_album))
    if not h:
        return False
    overlap = len(q & h) / len(h)
    return overlap >= 0.6 or titles_agree(hit_album, q_album)


_SQUARE_TAIL = re.compile(r"\s*\[[^\[\]]*\]\s*$")
_PAREN_TAIL = re.compile(r"\s*\([^()]*\)\s*$")
_OST_WORDS = re.compile(r"\b(?:ost|original soundtrack|original motion picture soundtrack|"
                        r"music from the motion picture)\b", re.IGNORECASE)
_TRAIL_YEAR = re.compile(r"\s*\(?(?:19|20)\d{2}\)?\s*$")
_LEAD_PAREN = re.compile(r"^\s*\([^()]*\)\s*")          # leading "(Sandy) Alex G"
_AKA_TAIL = re.compile(r"\s+a\.?k\.?a\.?\s+.*$", re.IGNORECASE)  # "J Dilla aka Jay Dee"


def _strip_tail(pat: re.Pattern, s: str) -> str:
    t = pat.sub("", s).strip()
    return t if t else s          # never strip a title down to nothing


def _clean_artist_term(artist: str) -> str:
    a = _strip_tail(_SQUARE_TAIL, artist)      # "!!! [Chik Chik Chik]" -> "!!!"
    a = _LEAD_PAREN.sub("", a)
    a = _AKA_TAIL.sub("", a)
    a = a.replace(":", " ").replace("/", " ")
    return " ".join(a.split()) or artist


def _clean_query_terms(artist: str, album: str) -> tuple[str, str]:
    """Strip scraper cruft that derails Discogs' free-text search: trailing
    [..]/(..) annotations ([Live], [OST], (Deluxe Edition)), OST words, a trailing
    year, and glued format badges on the album; a leading '(Sandy)' and an 'aka …'
    tail on the artist; and ':'/'/' that fuse a mis-split artist ('Jay
    Electronica:Act II'). Used as a second-pass query when the raw lookup misses;
    hit identity still comes from the canonical Discogs title."""
    a = album
    prev = None
    while prev != a:
        prev = a
        a = _strip_tail(_PAREN_TAIL, _strip_tail(_SQUARE_TAIL, a))
    a = _TRAIL_YEAR.sub("", _OST_WORDS.sub("", a)).strip()
    a = _strip_format(a) or album
    deglue = lambda s: " ".join(s.replace(":", " ").replace("/", " ").split())
    return _clean_artist_term(artist), deglue(a)


def discogs_lookup(artist: str, album: str, *, client: httpx.Client | None = None,
                   token: str | None = None, timeout: float = 6.0) -> DiscogsHit | None:
    """Locate a record's Discogs page the way a human googles it: throw the raw,
    unsplit 'artist album' string at Discogs' free-text search and take the top hit
    (preferring a master). Robust to the messy strings scrapers produce — no field
    constraints. If the raw query misses, retry once with a cleaned query (stripped
    of [..]/(..) annotations, OST/year/format badges). Returns the canonical URL +
    parsed identity, or None (best-effort; guarded against irrelevant top hits)."""
    own = client is None
    client = client or httpx.Client(timeout=timeout)
    tok = {"token": token} if token else {}

    def _search(q_artist: str, q_album: str) -> DiscogsHit | None:
        r = client.get(_DISCOGS_SEARCH,
                       params={"q": f"{q_artist} {q_album}".strip(), "per_page": 5, **tok},
                       headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
        results = r.json().get("results", [])
        hit = (next((x for x in results if x.get("type") == "master"), None)
               or next((x for x in results if x.get("type") == "release"), None))
        if not hit or not hit.get("id"):
            return None
        hit_artist, hit_album = _parse_discogs_title(hit.get("title", ""))
        if not _hit_plausible(q_artist, q_album, hit_artist, hit_album):
            return None
        kind = hit["type"]
        hid = int(hit["id"])
        return DiscogsHit(kind=kind, id=hid, url=discogs_url(kind, hid),
                          artist=hit_artist, album=hit_album)

    try:
        h = _search(artist, album)
        if h is None:
            clean = _clean_query_terms(artist, album)
            if clean != (artist, album):
                h = _search(*clean)
        return h
    except Exception:  # noqa: BLE001 — best-effort locator; any failure -> no hit
        return None
    finally:
        if own:
            client.close()


def find_existing_mb(mb, artist: str, album: str, *, client: httpx.Client | None = None,
                     token: str | None = None):
    """Existence check via the raw Discogs locator -> MB /ws/2/url round-trip: locate
    the record's Discogs page, then ask MB whether it links that page to a record
    whose title loosely agrees. Returns the MBUrlMatch or None. Best-effort — any
    failure yields None. `mb` is a MusicBrainzClient (duck-typed: needs find_by_url)."""
    try:
        dhit = discogs_lookup(artist, album, client=client, token=token)
        if not dhit:
            return None
        match = mb.find_by_url([dhit.url])
        if match and titles_agree(match.title, album):
            return match
        return None
    except Exception:  # noqa: BLE001 — existence check must never break a refresh
        return None


def enrich_album(artist: str, album: str, *, client: httpx.Client | None = None,
                 timeout: float = 4.0, discogs_token: str | None = None) -> Enrichment | None:
    own = client is None
    client = client or httpx.Client(timeout=timeout)
    try:
        providers = (_itunes, _deezer, partial(_discogs, token=discogs_token))
        for provider in providers:
            name = getattr(provider, "__name__", None) or getattr(
                getattr(provider, "func", None), "__name__", "provider")
            try:
                enr = provider(client, artist, album)
            except Exception as e:  # noqa: BLE001 — one provider failing is not fatal
                _log.info("enrich provider %s failed for %s - %s: %s", name, artist, album, e)
                enr = None
            if enr and enr.tracks:
                return enr
        return None
    finally:
        if own:
            client.close()
