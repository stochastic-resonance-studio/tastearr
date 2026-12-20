import logging
from datetime import datetime, timezone
from pydantic import BaseModel
from sqlmodel import Session, select
from tastearr.models import Suggestion, BannedArtist, UnmatchedItem
from tastearr.normalize import normalize_name
from tastearr.profile import build_profile, score_suggestion
from tastearr.schemas import RawAlbum

_log = logging.getLogger("tastearr.pipeline")


class RefreshResult(BaseModel):
    scraped: int = 0
    resolved: int = 0
    suggestions_upserted: int = 0
    skipped_sources: list[str] = []
    failed_resolves: int = 0
    unmatched_parked: int = 0
    # existing suggestions whose album became downloaded in Lidarr since the last
    # refresh (a wanted/absent -> downloaded transition) — "new in your library".
    newly_downloaded: int = 0


def _park_unmatched(session: Session, artist_key: str, album_key: str,
                    raw: RawAlbum, reason: str) -> None:
    srcs = raw.source.split(",")
    row = session.exec(
        select(UnmatchedItem).where(UnmatchedItem.artist_key == artist_key,
                                    UnmatchedItem.album_key == album_key)).first()
    now = datetime.now(timezone.utc)
    if row:
        # "resolved" is terminal — set either by a later text-resolve() success
        # (_clear_unmatched) or by a URL-existence hit at create-time. The latter
        # applies precisely to items whose text-resolve still fails, so re-parking
        # must NOT reopen them, or they'd flap resolved<->pending every refresh.
        if row.state == "resolved":
            return
        row.last_seen = now
        row.sources = sorted(set(row.sources) | set(srcs))
        row.source_details = raw.source_details
        if reason == "no_result" or row.reason == "no_result":
            row.reason = "no_result"          # strongest "missing" signal wins
        if not row.detail_url and raw.detail_url:
            row.detail_url = raw.detail_url
        session.add(row)
        return
    session.add(UnmatchedItem(
        artist_key=artist_key, album_key=album_key,
        artist_name=raw.artist, album_name=raw.album, year=raw.year,
        sources=srcs, source_details=raw.source_details, reason=reason,
        detail_url=raw.detail_url,
        first_seen=now, last_seen=now))


def _clear_unmatched(session: Session, artist_key: str, album_key: str, mbid: str) -> None:
    row = session.exec(
        select(UnmatchedItem).where(UnmatchedItem.artist_key == artist_key,
                                    UnmatchedItem.album_key == album_key)).first()
    if row and row.state != "resolved":
        row.state = "resolved"
        row.resolved_mbid = mbid
        row.last_seen = datetime.now(timezone.utc)
        session.add(row)


def _merge(raws: list[RawAlbum]) -> dict[tuple[str, str], RawAlbum]:
    merged: dict[tuple[str, str], RawAlbum] = {}
    for r in raws:
        key = (normalize_name(r.artist), normalize_name(r.album))
        detail = {"source": r.source, "rank": r.rank, "score": r.score}
        cur = merged.get(key)
        if not cur:
            nr = r.model_copy(deep=True)
            nr.source_details = [detail]
            merged[key] = nr
            continue
        cur.rank = min(cur.rank, r.rank)
        cur.score = max(cur.score or 0, r.score or 0) or None
        cur.genres = sorted(set(cur.genres) | set(r.genres))
        srcs = sorted(set(cur.source.split(",")) | {r.source})
        cur.source = ",".join(srcs)
        cur.source_details.append(detail)
        if r.year:
            cur.year = min(cur.year, r.year) if cur.year else r.year
        if not cur.detail_url and r.detail_url:
            cur.detail_url = r.detail_url
    return merged


def _prog(progress, **fields) -> None:
    """Merge live-progress fields into the caller's dict (surfaced via
    /api/refresh/status). A no-op when no progress sink was passed."""
    if progress is not None:
        progress.update(fields)


def run_refresh(session: Session, *, source_fetchers, mb, lidarr, years,
                sources, genre_prefs, macro_prefs, love_bonus: int = 25, auto_approve: bool = False,
                existence_check=None, progress: dict | None = None,
                log=_log) -> RefreshResult:
    res = RefreshResult()
    log.info("refresh start: %d sources, years %s", len(sources), years)
    _prog(progress, phase="scraping", source=None, scraped=0,
          resolve_done=0, resolve_total=0)
    raws: list[RawAlbum] = []
    for name in sources:
        fetch = source_fetchers.get(name)
        if not fetch:
            continue
        log.info("scraping %s…", name)
        _prog(progress, source=name)
        src_albums = 0
        src_years = 0
        for year in years:
            try:
                got = fetch(year)
                raws.extend(got)
                res.scraped += len(got)
                src_albums += len(got)
                if got:
                    src_years += 1
            except Exception as e:  # noqa: BLE001 — a source failure never aborts
                log.warning("source %s year %s failed: %s", name, year, e)
                if name not in res.skipped_sources:
                    res.skipped_sources.append(name)
        skipped = " (skipped, had failures)" if name in res.skipped_sources else ""
        log.info("%s: %d albums from %d year(s)%s", name, src_albums, src_years, skipped)
        _prog(progress, scraped=res.scraped)

    weights: dict[str, int] = {}
    album_states: dict[str, str] = {}
    if lidarr is not None:
        try:
            weights = build_profile(lidarr.get_library())
        except Exception as e:  # noqa: BLE001
            log.warning("lidarr library fetch failed: %s", e)
        try:
            # album-level ownership: tag suggestions "downloaded"/"wanted" instead
            # of dropping owned artists, so new releases from followed artists show
            # up (marked + filterable) rather than silently vanishing.
            album_states = lidarr.get_album_states()
        except Exception as e:  # noqa: BLE001 — a big album fetch failing just leaves tags "absent"
            log.warning("lidarr album states fetch failed: %s", e)

    banned = {b.artist_mbid for b in session.exec(select(BannedArtist)).all()}

    merged = _merge(raws)
    total = len(merged)
    log.info("resolving %d albums via MusicBrainz…", total)
    _prog(progress, phase="resolving", resolve_total=total, resolve_done=0)
    for done, ((artist_n, album_n), raw) in enumerate(merged.items(), start=1):
        # MusicBrainz is rate-limited to ~1 req/sec, so this loop is the long pole;
        # emit a throttled heartbeat (and update live progress) so the UI shows it
        # advancing instead of hanging silent until the final summary.
        if done % 25 == 0 or done == total:
            log.info("resolved %d/%d (upserted=%d parked=%d failed=%d)", done, total,
                     res.suggestions_upserted, res.unmatched_parked, res.failed_resolves)
        _prog(progress, resolve_done=done, upserted=res.suggestions_upserted,
              parked=res.unmatched_parked, failed=res.failed_resolves)
        try:
            resolution = mb.resolve(raw.artist, raw.album)
        except Exception as e:  # noqa: BLE001 — one artist's MB failure never aborts the run
            log.warning("MusicBrainz resolve failed for %s - %s: %s", raw.artist, raw.album, e)
            res.failed_resolves += 1
            continue
        if resolution is None or not resolution.artist_mbid or resolution.confidence == "none":
            # Text search missed. Before declaring it missing, try the URL existence
            # check (Discogs page -> MB /ws/2/url link) — the same signal the seed
            # endpoint uses — so refreshes catch records that only that probe finds.
            found_mbid = existence_check(raw.artist, raw.album) if existence_check else None
            if found_mbid:
                _clear_unmatched(session, artist_n, album_n, found_mbid)
                res.resolved += 1
                continue
            reason = "no_result" if resolution is None else "low_confidence"
            _park_unmatched(session, artist_n, album_n, raw, reason)
            res.unmatched_parked += 1
            continue
        # real MB match: this artist/album exists on MB, so drop any stale "missing" row
        _clear_unmatched(session, artist_n, album_n, resolution.artist_mbid)
        res.resolved += 1
        mbid = resolution.artist_mbid
        if mbid in banned:
            continue
        # album-level Lidarr ownership (not a skip): tag by the release-group id.
        lidarr_state = album_states.get(resolution.album_mbid, "absent")
        try:
            artist_genres = mb.artist_genres(mbid)
        except Exception as e:  # noqa: BLE001 — fall back to scraped genres, keep the artist
            log.warning("MusicBrainz genres failed for %s: %s", mbid, e)
            artist_genres = []
        genres = sorted(set(raw.genres) | set(artist_genres))
        gscore, compat = score_suggestion(genres, weights, genre_prefs, macro_prefs, love_bonus)
        year = raw.year or years[0]
        srcs = raw.source.split(",")
        # Albums Lidarr already knows about (downloaded or monitored/"wanted") are
        # auto-approved — you've effectively already accepted them.
        auto_owned = lidarr_state in ("downloaded", "wanted")
        existing = session.exec(select(Suggestion).where(Suggestion.artist_mbid == mbid)).first()
        if existing:
            if existing.state in ("banned", "removed"):
                continue
            existing.artist_name = resolution.artist_name or raw.artist
            existing.album_name = raw.album
            existing.year = year
            existing.sources = srcs
            existing.rank = raw.rank
            existing.score = raw.score or 0.0
            existing.confidence = resolution.confidence
            existing.genres = genres
            existing.genre_match_score = gscore
            existing.compatible = compat
            existing.album_mbid = resolution.album_mbid
            if existing.lidarr_state != "downloaded" and lidarr_state == "downloaded":
                res.newly_downloaded += 1        # became owned since last refresh
            existing.lidarr_state = lidarr_state
            # promote a still-pending pick once Lidarr owns it (never touch a manual
            # decision — banned/removed are already skipped, approved stays approved)
            if auto_owned and existing.state == "pending":
                existing.state = "approved"
                existing.decided_at = datetime.now(timezone.utc)
            existing.source_details = raw.source_details
            existing.updated_at = datetime.now(timezone.utc)
            session.add(existing)
        else:
            approved = auto_owned or (auto_approve and compat)
            session.add(Suggestion(
                artist_mbid=mbid, artist_name=resolution.artist_name or raw.artist,
                album_name=raw.album, year=year, sources=srcs, rank=raw.rank,
                score=raw.score or 0.0, confidence=resolution.confidence, genres=genres,
                genre_match_score=gscore, compatible=compat,
                state="approved" if approved else "pending",
                decided_at=datetime.now(timezone.utc) if approved else None,
                album_mbid=resolution.album_mbid, lidarr_state=lidarr_state,
                source_details=raw.source_details))
        res.suggestions_upserted += 1
    log.info("refresh done: scraped=%d resolved=%d upserted=%d failed=%d unmatched=%d newly_downloaded=%d",
             res.scraped, res.resolved, res.suggestions_upserted, res.failed_resolves,
             res.unmatched_parked, res.newly_downloaded)
    if res.newly_downloaded:
        log.info("%d album(s) became newly available in your Lidarr library since the last refresh",
                 res.newly_downloaded)
    _prog(progress, phase="done", upserted=res.suggestions_upserted,
          parked=res.unmatched_parked, failed=res.failed_resolves)
    session.commit()
    return res
