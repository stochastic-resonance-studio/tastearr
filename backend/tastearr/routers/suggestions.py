from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select, func
from tastearr.auth import require_auth
from tastearr.db import get_session
from tastearr.models import Suggestion, BannedArtist, AlbumDetail, UnmatchedItem
from tastearr import album_detail, warm
from tastearr.genre_taxonomy import macro_of, group_genres

router = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])

_STATE = {"approve": "approved", "ban": "banned", "remove": "removed", "reset": "pending"}


class BulkBody(BaseModel):
    ids: list[int]
    action: str


def _nicer_casing(new: str, cur: str) -> bool:
    """True if `new` is a better display casing than `cur`: prefer a form with some
    uppercase (e.g. "2 Tone" over "2 tone"); tie-break lexicographically."""
    new_has, cur_has = new != new.lower(), cur != cur.lower()
    if new_has != cur_has:
        return new_has
    return new < cur


def _displayed_genres(r: Suggestion, album_genres: dict[str, list[str]]) -> set[str]:
    """Casefolded union of a suggestion's own genres and the album-genre backfill
    (the same set shown on the card)."""
    return {g.casefold() for g in
            (set(r.genres or []) | set(album_genres.get(r.album_mbid, [])))}


def apply_action(session: Session, s: Suggestion, action: str) -> None:
    if action not in _STATE:
        raise HTTPException(400, "bad action")
    s.state = _STATE[action]
    s.decided_at = datetime.now(timezone.utc)
    session.add(s)
    if action == "ban" and not session.get(BannedArtist, s.artist_mbid):
        session.add(BannedArtist(artist_mbid=s.artist_mbid, artist_name=s.artist_name))
    if action == "reset":
        banned = session.get(BannedArtist, s.artist_mbid)
        if banned:
            session.delete(banned)


@router.get("/suggestions")
def list_suggestions(session: Session = Depends(get_session), state: str | None = None,
                     source: str | None = None, year: int | None = None,
                     confidence: str | None = None, genre: str | None = None,
                     genres: str | None = None,
                     macros: str | None = None,
                     compatible: bool | None = None, lidarr_view: str = "hide_downloaded",
                     sort: str = "match"):
    rows = session.exec(select(Suggestion)).all()
    # Lidarr-ownership visibility is a DISCOVERY convenience, applied only on the
    # pending/discover view — tracking views (approved/banned/removed) always show
    # everything, else an approved pick Lidarr later fulfils would vanish.
    #   hide_downloaded (default): hide albums already in your library
    #   hide_owned:                also hide "wanted" (monitored) — only truly-new show
    #   show_all:                  no ownership filtering
    hidden_states = {
        "hide_downloaded": {"downloaded"},
        "hide_owned": {"downloaded", "wanted"},
    }.get(lidarr_view or "hide_downloaded", set())

    def keep(r: Suggestion) -> bool:
        if state and r.state != state:
            return False
        if state in (None, "pending") and r.lidarr_state in hidden_states:
            return False
        if source and source not in r.sources:
            return False
        if year and r.year != year:
            return False
        if confidence and r.confidence != confidence:
            return False
        if compatible is not None and r.compatible != compatible:
            return False
        return True

    rows = [r for r in rows if keep(r)]

    # release_date lives on AlbumDetail (warmed lazily), joined via album_mbid.
    # Not every suggestion has a warmed detail, so it's best-effort: rows without
    # one fall back to their year for ordering and report release_date=null.
    mbids = {r.album_mbid for r in rows if r.album_mbid}
    dates: dict[str, str | None] = {}
    album_genres: dict[str, list[str]] = {}
    if mbids:
        for d in session.exec(
                select(AlbumDetail).where(AlbumDetail.album_mbid.in_(mbids))).all():
            dates[d.album_mbid] = d.release_date
            album_genres[d.album_mbid] = d.album_genres

    # Genre filter matches DISPLAYED genres (own ∪ album backfill), casefold, OR
    # across the comma-joined selection. Applied here because album_genres is only
    # loaded above. The legacy single `genre` param folds into the same set.
    wanted = {g.strip().casefold()
              for g in ",".join(x for x in (genre, genres) if x).split(",")
              if g.strip()}
    wanted_macros = {m.strip() for m in (macros or "").split(",") if m.strip()}
    if wanted or wanted_macros:
        def _match(r):
            dg = _displayed_genres(r, album_genres)         # casefolded genre set
            if wanted & dg:
                return True
            return bool(wanted_macros) and any(macro_of(g) in wanted_macros for g in dg)
        rows = [r for r in rows if _match(r)]

    def rel_key(r: Suggestion) -> str:
        # Full ISO date when known; else the year so un-warmed rows still land in
        # the right neighbourhood. "-00-00" keeps a year-only row alongside dated
        # releases of the same year under the descending sort below.
        return dates.get(r.album_mbid) or (f"{r.year:04d}-00-00" if r.year else "")

    if sort == "release":
        rows.sort(key=rel_key, reverse=True)
    elif sort == "created":
        # "Recently added": newest discovery first. created_at is set on insert and
        # left untouched on later-refresh updates, so this tracks first-seen, not
        # last-touched — i.e. genuinely new albums, not re-scraped existing ones.
        rows.sort(key=lambda r: r.created_at, reverse=True)
    else:
        keyf = {"match": lambda r: -r.genre_match_score, "rank": lambda r: r.rank,
                "year": lambda r: -r.year}.get(sort, lambda r: -r.genre_match_score)
        rows.sort(key=keyf)

    out = []
    for r in rows:
        payload = r.model_dump()
        payload["release_date"] = dates.get(r.album_mbid)
        # backfill display genres from the release-group when the artist had none
        extra = album_genres.get(r.album_mbid) or []
        if extra:
            payload["genres"] = sorted(set(payload["genres"]) | set(extra))
        out.append(payload)
    return out


@router.get("/suggestions/years")
def suggestion_years(session: Session = Depends(get_session), state: str | None = None):
    q = select(Suggestion.year)
    if state:
        q = q.where(Suggestion.state == state)
    return sorted({y for y in session.exec(q).all()}, reverse=True)


@router.get("/suggestions/sources")
def suggestion_sources(session: Session = Depends(get_session), state: str | None = None):
    # `sources` is a JSON list per row, so distinct sources = the union across
    # rows (computed in Python; SQLite can't DISTINCT JSON array elements). Driven
    # by the data, not the settings, so results from a since-disabled source stay
    # filterable as long as their rows exist.
    q = select(Suggestion.sources)
    if state:
        q = q.where(Suggestion.state == state)
    seen: set[str] = set()
    for lst in session.exec(q).all():
        seen.update(lst or [])
    return sorted(seen)


@router.get("/suggestions/genres")
def suggestion_genres(session: Session = Depends(get_session), state: str | None = None):
    # Distinct DISPLAYED genres (own ∪ album backfill) across the state's rows, so
    # every filter option yields results. Data-driven, like /suggestions/sources.
    q = select(Suggestion)
    if state:
        q = q.where(Suggestion.state == state)
    rows = session.exec(q).all()
    seen: set[str] = set()
    mbids: set[str] = set()
    for r in rows:
        seen.update(r.genres or [])
        if r.album_mbid:
            mbids.add(r.album_mbid)
    if mbids:
        for d in session.exec(
                select(AlbumDetail).where(AlbumDetail.album_mbid.in_(mbids))).all():
            seen.update(d.album_genres or [])
    # Collapse case-variant duplicates (sources tag with different casing) to one
    # option, preferring a cased form for display; the filter is casefold-insensitive
    # so either casing matches the same rows. Sort case-insensitively.
    canon: dict[str, str] = {}
    for g in seen:
        k = g.casefold()
        if k not in canon or _nicer_casing(g, canon[k]):
            canon[k] = g
    return group_genres(canon.values())


class WarmBody(BaseModel):
    ids: list[int]


@router.post("/detail/warm")
def warm_details(body: WarmBody):
    warm.enqueue(body.ids)
    return {"queued": len(body.ids)}


@router.post("/suggestions/{sid}/{action}")
def act(sid: int, action: str, session: Session = Depends(get_session)):
    s = session.get(Suggestion, sid)
    if not s:
        raise HTTPException(404, "not found")
    apply_action(session, s, action)
    session.commit()
    return {"ok": True, "state": s.state}


@router.get("/suggestions/{sid}/detail")
def detail(sid: int, session: Session = Depends(get_session)):
    s = session.get(Suggestion, sid)
    if not s:
        raise HTTPException(404, "not found")
    if s.album_mbid:
        row = session.get(AlbumDetail, s.album_mbid)
        if row:
            return album_detail.to_payload(row)
        # cold: warm it with PRIORITY (the user is looking at it now) so it jumps
        # ahead of the bulk backfill, and tell the UI to poll until it lands
        warm.enqueue([sid], priority=True)
        return album_detail.empty_payload(s.artist_mbid, s.album_mbid, warming=True)
    # no album to fetch → nothing to warm, don't make the UI poll forever
    return album_detail.empty_payload(s.artist_mbid, s.album_mbid, warming=False)


@router.get("/stats")
def stats(session: Session = Depends(get_session)):
    out = {"pending": 0, "approved": 0, "banned": 0, "removed": 0}
    rows = session.exec(select(Suggestion.state, func.count()).group_by(Suggestion.state)).all()
    for state, n in rows:
        if state in out:
            out[state] = n
    out["unmatched"] = session.exec(
        select(func.count()).select_from(UnmatchedItem).where(
            UnmatchedItem.state == "pending")).one()
    return out


@router.post("/suggestions/bulk")
def bulk(body: BulkBody, session: Session = Depends(get_session)):
    for sid in body.ids:
        s = session.get(Suggestion, sid)
        if s:
            apply_action(session, s, body.action)
    session.commit()
    return {"ok": True, "count": len(body.ids)}
