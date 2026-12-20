"""Background worker that warms AlbumDetail for viewed suggestions.

The sole MusicBrainz fetcher for album detail: one daemon thread, one item at a
time, paused whenever a refresh/backfill is using MB (1 req/sec budget). The
detail endpoint enqueues ids on a cache miss; the frontend enqueues the visible
list on load.
"""
import logging
import threading
import time

import httpx
from sqlmodel import Session, select

from tastearr import album_detail
from tastearr.clients.musicbrainz import MusicBrainzClient
from tastearr.clients import album_enrich
from tastearr.config import get_settings
from tastearr.db import engine
from tastearr.models import AlbumDetail, Suggestion

_log = logging.getLogger("tastearr.warm")
_lock = threading.Lock()
_queue: set[int] = set()
_priority: set[int] = set()          # viewed items — drained before the bulk backlog
_wake = threading.Event()
_started = False


def enqueue(ids: list[int], priority: bool = False) -> None:
    """Queue suggestion ids for detail warming. priority=True (a user opened the
    row) jumps ahead of the bulk backfill so the panel fills in seconds, not after
    the whole ~1500-item backlog drains at MusicBrainz's 1 req/sec."""
    if not ids:
        return
    with _lock:
        (_priority if priority else _queue).update(ids)
    _wake.set()


def _pending() -> int:
    with _lock:
        return len(_priority) + len(_queue)


def enqueue_unwarmed(session: Session) -> int:
    """Queue every resolved suggestion (album_mbid set) that has no persisted
    AlbumDetail yet, so the warm worker fetches release date / tracklist for the
    whole catalogue — not just rows a user happened to open. Called at the end of
    each discovery run; because it re-sweeps all stragglers every time, a normal
    weekly refresh doubles as a recurring detail-backfill sweep. Returns the
    count enqueued."""
    warmed = set(session.exec(select(AlbumDetail.album_mbid)).all())
    ids = [
        sid for sid, mbid in session.exec(
            select(Suggestion.id, Suggestion.album_mbid).where(Suggestion.album_mbid != "")
        ).all()
        if sid is not None and mbid not in warmed
    ]
    enqueue(ids)
    return len(ids)


def backfill_deezer_ids(session: Session, *, sleep: float = 0.5) -> int:
    """One-shot: fill deezer_album_id on AlbumDetail rows that lack one, using the
    album's artist/album names from its matching Suggestion. Deezer-only (no MB),
    so it is not bound by the MusicBrainz rate limiter, but is throttled with a
    `sleep` between requests to be gentle on Deezer, and pauses (stopping the pass
    early) whenever a refresh/backfill is using MusicBrainz — it's a one-shot
    backfill retried on next startup, so stopping is fine. Best-effort per row.
    Returns the number of rows updated."""
    rows = session.exec(
        select(AlbumDetail).where(AlbumDetail.deezer_album_id.is_(None))
    ).all()
    updated = 0
    for row in rows:
        if _paused():
            break
        s = session.exec(
            select(Suggestion).where(Suggestion.album_mbid == row.album_mbid)
        ).first()
        if not s:
            continue
        did = album_enrich.deezer_album_id(s.artist_name, s.album_name)
        time.sleep(sleep)
        if did is None:
            continue
        row.deezer_album_id = did
        session.add(row)
        session.commit()
        updated += 1
    return updated


def _pop() -> int | None:
    with _lock:
        if _priority:
            return _priority.pop()
        return _queue.pop() if _queue else None


def _paused() -> bool:
    # Never fetch detail while a refresh/backfill is using MusicBrainz.
    from tastearr.runner import STATUS, BACKFILL
    return STATUS["running"] or BACKFILL["running"]


def _warm_one(session: Session, mb, sid: int) -> bool:
    """Fetch+store one suggestion's album detail. Returns True if it actually
    fetched (False if the row is gone, has no album, or is already warmed)."""
    s = session.get(Suggestion, sid)
    if not s or not s.album_mbid:
        return False
    if session.get(AlbumDetail, s.album_mbid):
        return False
    album_detail.fetch_and_store(session, mb, s.album_mbid, s.artist_mbid,
                                 s.artist_name, s.album_name)
    return True


def _run() -> None:
    while True:
        if _pending() == 0:
            _wake.wait(timeout=30)
            _wake.clear()
            continue
        # Drain the whole backlog under ONE MusicBrainzClient so its 1 req/sec
        # limiter spans every item (a fresh client per item would reset the limiter
        # and let each item's first call burst past MB's limit). The client is
        # released between drains, so a long pause never holds a DB session open.
        if _paused():
            time.sleep(2)
            continue
        try:
            with Session(engine) as session:
                contact = get_settings().musicbrainz_contact
                with httpx.Client() as c:
                    mb = MusicBrainzClient(c, session, contact)
                    _drain(session, mb)
        except Exception as e:  # noqa: BLE001 — never let the worker thread die
            _log.warning("warm loop error: %s", e)


def _drain(session: Session, mb) -> None:
    """Warm queued ids one at a time with the shared `mb` (so its 1 req/sec
    limiter spans the whole backlog), stopping if a refresh/backfill starts.
    Emits throttled progress to the tastearr logger (shown on the Activity page)."""
    start = _pending()
    if start:
        _log.info("warming album detail: %d queued", start)
    done = 0
    while not _paused():
        sid = _pop()
        if sid is None:
            break
        try:
            if _warm_one(session, mb, sid):
                done += 1
                if done % 20 == 0:
                    _log.info("warmed %d album detail(s), ~%d remaining", done, _pending())
        except Exception as e:  # noqa: BLE001 — drop one; a later view re-enqueues
            _log.warning("warm failed for %s: %s", sid, e)
    if done:
        _log.info("warming paused/idle: %d fetched this batch, %d still queued", done, _pending())


def start() -> None:
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_run, daemon=True).start()
