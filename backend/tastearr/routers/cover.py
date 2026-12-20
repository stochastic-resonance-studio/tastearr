"""Cover-art proxy + on-disk cache.

Serves album cover art by release-group MBID from a local disk cache, fetching
from the Cover Art Archive on a miss and negative-caching albums that have no
art (so we never re-hammer CAA for them). Unauthenticated on purpose: a browser
`<img>` tag cannot send the app password, and this only serves public art keyed
by a sanitized MBID.
"""
import os
import re

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from tastearr.config import get_settings

import logging
_log = logging.getLogger("tastearr.cover")

router = APIRouter()

# MusicBrainz IDs are hex + dashes; reject anything else so the MBID can never
# be used to escape the cache directory (path traversal).
_MBID_RE = re.compile(r"^[0-9a-fA-F-]{1,64}$")
_EXT_BY_TYPE = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}
_TYPE_BY_EXT = {v: k for k, v in _EXT_BY_TYPE.items()}
_CACHE_HEADERS = {"Cache-Control": "public, max-age=604800"}  # 7 days


def _cache_dir() -> str:
    s = get_settings()
    if s.cover_cache_dir:
        base = s.cover_cache_dir
    else:
        db_dir = os.path.dirname(s.db_path) if s.db_path and s.db_path != ":memory:" else "."
        base = os.path.join(db_dir or ".", "covers")
    os.makedirs(base, exist_ok=True)
    return base


def _find_cached(mbid: str, d: str) -> str | None:
    for ext in ("jpg", "png", "webp", "gif"):
        p = os.path.join(d, f"{mbid}.{ext}")
        if os.path.isfile(p):
            return p
    return None


@router.get("/api/cover/{mbid}")
def cover(mbid: str):
    if not _MBID_RE.match(mbid):
        raise HTTPException(404, "not found")
    d = _cache_dir()

    cached = _find_cached(mbid, d)
    if cached:
        ext = cached.rsplit(".", 1)[-1]
        return FileResponse(cached, media_type=_TYPE_BY_EXT.get(ext, "image/jpeg"), headers=_CACHE_HEADERS)

    miss_marker = os.path.join(d, f"{mbid}.none")
    if os.path.isfile(miss_marker):
        raise HTTPException(404, "no cover")

    url = f"https://coverartarchive.org/release-group/{mbid}/front-500"
    try:
        with httpx.Client(follow_redirects=True, timeout=20) as c:
            r = c.get(url)
    except httpx.HTTPError as e:
        # Transient upstream failure (CAA 5xx / redirect timeout). Do NOT
        # negative-cache — let it retry later. Return 404 (not 502) so the UI
        # just shows its placeholder and the log stays quiet.
        _log.warning("cover fetch failed for %s: %s", mbid, e)
        raise HTTPException(404, "cover unavailable")

    if r.status_code == 200 and r.content:
        ctype = r.headers.get("content-type", "image/jpeg").split(";")[0].strip()
        ext = _EXT_BY_TYPE.get(ctype, "jpg")
        with open(os.path.join(d, f"{mbid}.{ext}"), "wb") as f:
            f.write(r.content)
        return Response(r.content, media_type=_TYPE_BY_EXT.get(ext, "image/jpeg"), headers=_CACHE_HEADERS)

    if r.status_code == 404:
        open(miss_marker, "wb").close()  # negative-cache: this album has no art
    raise HTTPException(404, "no cover")
