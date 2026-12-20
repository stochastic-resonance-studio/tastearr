import json
import re
import time

import httpx
from sqlmodel import Session

from tastearr.clients.mb_urls import canonicalize_external_url
from tastearr.models import MBCache
from tastearr.normalize import normalize_name
from tastearr.schemas import MBResolution, MBUrlMatch

BASE = "https://musicbrainz.org/ws/2"
ALIAS_LOOKUP_MIN_SCORE = 85  # only spend an alias lookup on a high-score name mismatch

# Splits a multi-artist credit on the first collaborator separator so we can also
# search MB by the primary (album) artist alone — a quoted "A / B / C" Lucene query
# often returns nothing, while "A" matches the release-group's lead credit.
_ARTIST_SEP = re.compile(
    r"\s*(?:/|,|&|\bfeat\.?\b|\bft\.?\b|\bfeaturing\b|\bwith\b|\bvs\.?\b|\bversus\b)\s*",
    re.IGNORECASE)

_CONFIDENCE_RANK = {"high": 2, "fuzzy": 1, "none": 0}


def primary_artist(name: str) -> str:
    return _ARTIST_SEP.split(name, 1)[0].strip()


class MusicBrainzClient:
    # MusicBrainz soft-rate-limits with 503 and 429 under load; these are
    # transient and should be retried with backoff, not treated as fatal.
    _RETRY_STATUS = (429, 503, 502, 504)
    _LINK_LABELS = {"wikipedia": "Wikipedia", "wikidata": "Wikidata",
                    "official homepage": "Official", "discogs": "Discogs",
                    "allmusic": "AllMusic"}

    def __init__(self, client: httpx.Client, session: Session, contact: str,
                 min_interval: float = 1.0, max_retries: int = 3,
                 request_timeout: float = 30.0):
        self._c = client
        self._s = session
        self._ua = f"tastearr/0.1 ({contact})"
        self._min_interval = min_interval
        self._max_retries = max_retries
        self._timeout = request_timeout
        self._last = 0.0

    def _get_json(self, url: str, cache_key: str) -> dict:
        cached = self._s.get(MBCache, cache_key)
        if cached:
            return json.loads(cached.payload)
        attempt = 0
        while True:
            wait = self._min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            resp = self._c.get(url, headers={"User-Agent": self._ua}, timeout=self._timeout)
            self._last = time.monotonic()
            if resp.status_code in self._RETRY_STATUS and attempt < self._max_retries:
                attempt += 1
                retry_after = resp.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    delay = float(retry_after)
                else:
                    # exponential backoff seeded by the rate-limit interval
                    delay = max(self._min_interval, 0.0) * (2 ** (attempt - 1))
                if delay > 0:
                    time.sleep(delay)
                continue
            resp.raise_for_status()
            break
        data = resp.json()
        self._s.add(MBCache(key=cache_key, payload=json.dumps(data)))
        self._s.commit()
        return data

    def resolve(self, artist: str, album: str) -> MBResolution | None:
        q = f'artist:"{artist}" AND releasegroup:"{album}"'
        url = str(httpx.URL(f"{BASE}/release-group",
                             params={"query": q, "fmt": "json", "limit": 3}))
        data = self._get_json(url, f"rg::{normalize_name(artist)}::{normalize_name(album)}")
        groups = data.get("release-groups") or []
        if not groups:
            # The quoted field query is exact on the indexed strings, so a
            # typographic mismatch (e.g. MB's "Chloe × Halle" vs a scraped "Chloe x
            # Halle") returns nothing. Retry as a token free-text query, which
            # matches on words; the confidence gate below still guards precision.
            fturl = str(httpx.URL(f"{BASE}/release-group",
                                  params={"query": f"{artist} {album}", "fmt": "json", "limit": 3}))
            data = self._get_json(
                fturl, f"rgft::{normalize_name(artist)}::{normalize_name(album)}")
            groups = data.get("release-groups") or []
        if not groups:
            return None
        top = groups[0]
        ac = (top.get("artist-credit") or [{}])[0]
        artist_obj = ac.get("artist", {})
        artist_mbid = artist_obj.get("id", "")
        artist_name = artist_obj.get("name", "")        # canonical primary name
        try:
            mb_score = int(top.get("score", 0))
        except (ValueError, TypeError):
            mb_score = 0
        q_norm = normalize_name(artist)
        # Match against the hit's inline names first (credited-as, primary, sort-name).
        inline = {normalize_name(n) for n in
                  (ac.get("name"), artist_obj.get("name"), artist_obj.get("sort-name")) if n}
        same_artist = q_norm in inline
        # Only on a high-score name mismatch is it worth an alias lookup (the moniker case).
        if not same_artist and mb_score >= ALIAS_LOOKUP_MIN_SCORE and artist_mbid:
            same_artist = q_norm in self.artist_aliases(artist_mbid)
        same_title = normalize_name(top.get("title", "")) == normalize_name(album)
        if same_artist and same_title:
            confidence = "high"
        elif mb_score >= 70:
            confidence = "fuzzy"
        else:
            confidence = "none"
        return MBResolution(artist_mbid=artist_mbid, artist_name=artist_name,
                             album_mbid=top.get("id", ""), confidence=confidence,
                             mb_score=mb_score)

    def resolve_best(self, artist: str, album: str,
                     extra_artists: tuple[str, ...] = ()) -> MBResolution | None:
        """Name-search existence check: resolve `album` against several artist
        spellings and return the strongest hit, or None if none clears the "none"
        floor. Tries the raw artist, any `extra_artists` (e.g. an enrichment
        provider's cleaned credit), and the primary artist of each — so a mangled
        multi-artist string like "A / B / C" still finds the record via "A".
        Stops early on a `high` hit. Best-effort: a variant that errors is skipped."""
        variants: list[str] = []
        for a in (artist, *extra_artists):
            for cand in (a, primary_artist(a)):
                c = (cand or "").strip()
                if c and c not in variants:
                    variants.append(c)
        best: MBResolution | None = None
        for v in variants:
            try:
                r = self.resolve(v, album)
            except Exception:  # noqa: BLE001 — one variant failing must not abort the search
                continue
            if r and (best is None or
                      _CONFIDENCE_RANK.get(r.confidence, 0) > _CONFIDENCE_RANK.get(best.confidence, 0)):
                best = r
            if best is not None and best.confidence == "high":
                break
        if best is None or best.confidence == "none":
            return None
        return best

    def artist_genres(self, mbid: str) -> list[str]:
        url = str(httpx.URL(f"{BASE}/artist/{mbid}",
                             params={"inc": "genres+tags", "fmt": "json"}))
        data = self._get_json(url, f"artist::{mbid}")
        genres = [g["name"] for g in data.get("genres", []) if g.get("name")]
        if not genres:
            genres = [t["name"] for t in data.get("tags", []) if t.get("name")]
        return genres

    def artist_aliases(self, mbid: str) -> set[str]:
        """Normalized set of the artist's name, sort-name, and aliases — for
        moniker/alias-aware matching. Cached via _get_json; best-effort (any
        error yields an empty set so it never breaks resolve())."""
        if not mbid:
            return set()
        url = str(httpx.URL(f"{BASE}/artist/{mbid}",
                            params={"inc": "aliases", "fmt": "json"}))
        try:
            data = self._get_json(url, f"artistaliases::{mbid}")
        except Exception:  # noqa: BLE001 — alias lookup must never break resolution
            return set()
        names = [data.get("name"), data.get("sort-name")]
        names += [a.get("name") for a in (data.get("aliases") or [])]
        return {normalize_name(n) for n in names if n}

    def find_by_url(self, urls: list[str]) -> MBUrlMatch | None:
        """Return an MB release-group/release already linked to any of `urls`
        (canonicalized), or None. High-precision existence check to avoid
        creating duplicate MB records. Best-effort: any error -> None."""
        canon = []
        for u in urls:
            c = canonicalize_external_url(u)
            if c and c not in canon:
                canon.append(c)
        if not canon:
            return None
        url = str(httpx.URL(f"{BASE}/url", params={
            "resource": canon, "inc": "release-rels+release-group-rels", "fmt": "json"}))
        try:
            data = self._get_json(url, f"urlrels::{'|'.join(sorted(canon))}")
        except Exception:  # noqa: BLE001 — unknown URL (404) or MB down -> not found
            return None
        entries = data.get("urls") or [data]
        # Prefer a release-group match; fall back to a release match.
        for key, entity in (("release-group", "release-group"),
                            ("release_group", "release-group"),
                            ("release", "release")):
            for entry in entries:
                for rel in entry.get("relations", []) or []:
                    tgt = rel.get(key)
                    if tgt and tgt.get("id"):
                        return MBUrlMatch(mbid=tgt["id"], entity=entity,
                                          source_url=entry.get("resource", ""),
                                          mb_url=f"https://musicbrainz.org/{entity}/{tgt['id']}",
                                          title=tgt.get("title", ""))
        return None

    def release_group_detail(self, album_mbid: str) -> dict:
        if not album_mbid:
            return {}
        # inc=genres is free here (same request) and recovers a genre for many
        # albums whose ARTIST has no MB genre/tags. Curated genres only, not the
        # noisy `tags` (which carry review-site names / rating strings).
        url = str(httpx.URL(f"{BASE}/release-group/{album_mbid}",
                            params={"inc": "genres", "fmt": "json"}))
        return self._get_json(url, f"rgdetail::{album_mbid}")

    def tracklist(self, album_mbid: str) -> list[dict]:
        if not album_mbid:
            return []
        rg = self._get_json(
            str(httpx.URL(f"{BASE}/release-group/{album_mbid}",
                          params={"inc": "releases", "fmt": "json"})),
            f"rgreleases::{album_mbid}")
        releases = rg.get("releases") or []
        if not releases:
            return []
        official = [r for r in releases if r.get("status") == "Official"]
        pool = sorted(official or releases, key=lambda r: r.get("date") or "9999")
        rel_id = pool[0].get("id")
        if not rel_id:
            return []
        data = self._get_json(
            str(httpx.URL(f"{BASE}/release/{rel_id}",
                          params={"inc": "recordings", "fmt": "json"})),
            f"release::{rel_id}")
        out: list[dict] = []
        for medium in data.get("media", []):
            for t in medium.get("tracks", []):
                out.append({"position": t.get("position"),
                            "title": t.get("title", ""),
                            "length_ms": t.get("length")})
        return out

    def artist_detail(self, artist_mbid: str) -> dict:
        if not artist_mbid:
            return {"area": None, "tags": [], "links": []}
        data = self._get_json(
            str(httpx.URL(f"{BASE}/artist/{artist_mbid}",
                          params={"inc": "tags+url-rels", "fmt": "json"})),
            f"artistdetail::{artist_mbid}")
        area = (data.get("area") or {}).get("name")
        tags = sorted((t for t in data.get("tags", []) if t.get("name")),
                      key=lambda t: -(t.get("count") or 0))
        links = []
        for rel in data.get("relations", []):
            label = self._LINK_LABELS.get(rel.get("type", ""))
            resource = (rel.get("url") or {}).get("resource")
            if label and resource:
                links.append({"label": label, "url": resource})
        return {"area": area, "tags": [t["name"] for t in tags][:8], "links": links}
