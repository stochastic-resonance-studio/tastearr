from datetime import datetime, timezone
import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from tastearr.auth import require_auth
from tastearr.clients.album_enrich import (
    _clean_query_terms, discogs_lookup, enrich_album, titles_agree)
from tastearr.clients.mb_urls import discogs_url
from tastearr.clients.musicbrainz import MusicBrainzClient
from tastearr.clients.page_links import fetch_page_links
from tastearr.config import get_settings
from tastearr.db import get_session
from tastearr.models import UnmatchedItem
from tastearr.musicbrainz_seed import (
    SEED_ACTION,
    build_release_seed_fields,
    build_release_seed_url,
)
from tastearr import settings_service

router = APIRouter(prefix="/api/missing", dependencies=[Depends(require_auth)])

_ACTIONS = {"submit": "submitted", "ignore": "ignored", "reset": "pending"}


@router.get("")
def list_missing(session: Session = Depends(get_session),
                 state: str = "pending", sort: str = "last_seen"):
    q = select(UnmatchedItem).where(UnmatchedItem.state == state)
    rows = session.exec(q).all()
    keyf = {"last_seen": lambda r: r.last_seen, "year": lambda r: (r.year or 0)}.get(
        sort, lambda r: r.last_seen)
    rows.sort(key=keyf, reverse=True)
    return [r.model_dump() for r in rows]


@router.get("/{item_id}/seed")
def seed(item_id: int, session: Session = Depends(get_session)):
    row = session.get(UnmatchedItem, item_id)
    if not row:
        raise HTTPException(404, "not found")
    token = settings_service.get_config(session).get("discogs_token", "")
    enr = enrich_album(row.artist_name, row.album_name, discogs_token=token or None)
    # Locate the record's Discogs page the way a human googles it (raw, unsplit
    # query). Robust to messy scraped strings where structured enrichment search
    # fails; feeds both the URL existence probe and a cleaner name search below.
    dhit = discogs_lookup(row.artist_name, row.album_name, token=token or None)
    fields = build_release_seed_fields(
        row.artist_name, row.album_name, row.year, sources=row.sources,
        tracks=(enr.tracks if enr else None))
    url = build_release_seed_url(row.artist_name, row.album_name, row.year,
                                 sources=row.sources)
    # The release editor only seeds from a POST, so the client submits `fields`
    # as a hidden POST form to `action`; `url` is a GET-fallback for reference.
    if enr:
        enrichment = {"matched": True, "source": enr.source, "artist": enr.artist,
                      "album": enr.album, "cover_url": enr.cover_url,
                      "tracks": [t.model_dump() for t in enr.tracks]}
    else:
        enrichment = {"matched": False, "source": None, "artist": None, "album": None,
                      "cover_url": None, "tracks": []}
    existing_mb = None
    # Both strict and loose (token-subset) Discogs matches may drive the probe: the
    # MB /ws/2/url round-trip is an independent, EXACT Discogs<->MB link, so it is a
    # high-precision existence signal on its own. A loose match (mangled input) is
    # only trusted when the MB record it resolves to has a title that loosely agrees
    # with the scraped album — that guards against a subset match having landed on
    # the wrong Discogs release. A strict match needs no such confirmation.
    if enr and (enr.discogs_master_id or enr.discogs_release_id):
        candidates = []
        if enr.discogs_master_id:
            candidates.append(discogs_url("master", enr.discogs_master_id))
        if enr.discogs_release_id:
            candidates.append(discogs_url("release", enr.discogs_release_id))
        try:
            # Fast probe: 6s timeout + a single retry. MB returns transient 503s
            # ("busy") ~1-in-4 under load (observed live), so one retry cuts missed
            # hits sharply while staying bounded (~13s worst case) — not the ~90s a
            # full 3-retry/30s-timeout probe could hang the click for.
            with httpx.Client() as hc:
                mb = MusicBrainzClient(hc, session, get_settings().musicbrainz_contact,
                                       max_retries=1, request_timeout=6.0)
                match = mb.find_by_url(candidates)
        except Exception:  # noqa: BLE001 — existence check must never break seeding
            match = None
        if match and enr.discogs_via_subset and not titles_agree(match.title, row.album_name):
            match = None  # loose Discogs match not confirmed by the MB record's title
        if match:
            row.state = "resolved"
            row.resolved_mbid = match.mbid
            session.add(row)
            session.commit()
            existing_mb = {"mbid": match.mbid, "entity": match.entity, "url": match.mb_url}
    # Raw-Discogs-lookup URL probe: catches records MB links to Discogs even when
    # enrich_album found nothing usable (its structured search missed). The lookup
    # is a loose locator, so trust the match only when the MB record's title agrees.
    if existing_mb is None and dhit:
        try:
            with httpx.Client() as hc:
                mb = MusicBrainzClient(hc, session, get_settings().musicbrainz_contact,
                                       max_retries=1, request_timeout=6.0)
                match = mb.find_by_url([dhit.url])
            if match and titles_agree(match.title, row.album_name):
                row.state = "resolved"
                row.resolved_mbid = match.mbid
                session.add(row)
                session.commit()
                existing_mb = {"mbid": match.mbid, "entity": match.entity, "url": match.mb_url}
        except Exception:  # noqa: BLE001 — raw-lookup existence check must never break seeding
            pass
    if existing_mb is None and row.detail_url:
        try:
            fs = settings_service.get_config(session).get("flaresolverr_url", "")
            with httpx.Client() as hc:
                links = fetch_page_links(row.detail_url, flaresolverr_url=fs, client=hc)
                if links:
                    mb = MusicBrainzClient(hc, session, get_settings().musicbrainz_contact,
                                           max_retries=1, request_timeout=6.0)
                    match = mb.find_by_url(links)
                    if match:
                        row.state = "resolved"
                        row.resolved_mbid = match.mbid
                        session.add(row)
                        session.commit()
                        existing_mb = {"mbid": match.mbid, "entity": match.entity, "url": match.mb_url}
        except Exception:  # noqa: BLE001 — source-page existence check must never break seeding
            pass
    # Third pass: name search. Many MB release-groups carry no external-URL
    # relationship, so the URL probes above can't see them. A text search by
    # artist+album (trying provider-cleaned and primary-artist spellings) is the
    # only way to catch those. High confidence (exact title + artist match) is
    # trusted enough to auto-resolve; a fuzzy hit is surfaced as a hint only, so
    # the user can eyeball it rather than risk a wrong silent resolve.
    possible_mb = None
    if existing_mb is None:
        try:
            # Prefer the raw Discogs hit's CLEAN artist/album for the query — the
            # scraped strings may be mangled (bad split, credited-as name), which
            # keeps a real match at "fuzzy". Fall back to the scraped values.
            if dhit:
                name_artist, name_album = dhit.artist, dhit.album
                extra = tuple(a for a in (row.artist_name, enr.artist if enr else None) if a)
            else:
                # No Discogs page — clean the scraped strings ([Live]/OST/badges,
                # leading '(...)', 'aka' tails) so the text search isn't derailed.
                name_artist, name_album = _clean_query_terms(row.artist_name, row.album_name)
                extra = tuple(a for a in (row.artist_name, enr.artist if enr else None) if a)
            with httpx.Client() as hc:
                mb = MusicBrainzClient(hc, session, get_settings().musicbrainz_contact,
                                       max_retries=1, request_timeout=6.0)
                res = mb.resolve_best(name_artist, name_album, extra_artists=extra)
            if res and res.confidence == "high":
                row.state = "resolved"
                row.resolved_mbid = res.album_mbid
                session.add(row)
                session.commit()
                existing_mb = {"mbid": res.album_mbid, "entity": "release-group",
                               "url": f"https://musicbrainz.org/release-group/{res.album_mbid}"}
            elif res and res.confidence == "fuzzy":
                possible_mb = {"mbid": res.album_mbid, "entity": "release-group",
                               "url": f"https://musicbrainz.org/release-group/{res.album_mbid}",
                               "artist_name": res.artist_name, "confidence": "fuzzy"}
        except Exception:  # noqa: BLE001 — name-search existence check must never break seeding
            pass
    return {"action": SEED_ACTION, "fields": fields, "enrichment": enrichment,
            "existing_mb": existing_mb, "possible_mb": possible_mb, "url": url}


@router.post("/{item_id}/{action}")
def act(item_id: int, action: str, session: Session = Depends(get_session)):
    if action not in _ACTIONS:
        raise HTTPException(400, "bad action")
    row = session.get(UnmatchedItem, item_id)
    if not row:
        raise HTTPException(404, "not found")
    row.state = _ACTIONS[action]
    if action == "submit":
        row.submitted_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    return {"ok": True, "state": row.state}
