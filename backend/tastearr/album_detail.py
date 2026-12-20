"""Shared helpers to fetch, persist, and render album detail (release date,
tracklist, artist area/tags/links). The parsed detail lives in the AlbumDetail
table; MusicBrainz is only ever hit by the warm worker, never the request path.
"""
from sqlmodel import Session

from tastearr.models import AlbumDetail
from tastearr.clients import album_enrich


def to_payload(row: AlbumDetail) -> dict:
    return {
        "artist_mbid": row.artist_mbid,
        "album_mbid": row.album_mbid,
        "release_date": row.release_date,
        "tracklist": row.tracklist,
        "artist": {"area": row.artist_area, "tags": row.artist_tags, "links": row.artist_links},
        "album_genres": row.album_genres,
        "deezer_album_id": row.deezer_album_id,
        "warming": False,  # persisted → complete, no more polling
    }


def empty_payload(artist_mbid: str, album_mbid: str, warming: bool = False) -> dict:
    # `warming` tells the UI a background warm is in flight, so an open drawer
    # should poll until the detail is persisted, then stop.
    return {"artist_mbid": artist_mbid, "album_mbid": album_mbid,
            "release_date": None, "tracklist": [],
            "artist": {"area": None, "tags": [], "links": []},
            "album_genres": [],
            "deezer_album_id": None,
            "warming": warming}


def fetch_and_store(session: Session, mb, album_mbid: str, artist_mbid: str,
                    artist_name: str = "", album_name: str = "") -> AlbumDetail:
    """Fetch full detail from MusicBrainz and persist it. Raises if any MB call
    fails — the caller must not persist partial detail (a transient failure would
    otherwise be cached permanently). The Deezer album-id lookup is best-effort:
    a miss/error yields None and never blocks the MB detail."""
    rg = mb.release_group_detail(album_mbid)
    tracks = mb.tracklist(album_mbid)
    artist = mb.artist_detail(artist_mbid)
    album_genres = [g["name"] for g in rg.get("genres", []) if g.get("name")]
    deezer_id = album_enrich.deezer_album_id(artist_name, album_name)
    row = AlbumDetail(
        album_mbid=album_mbid,
        artist_mbid=artist_mbid,
        release_date=rg.get("first-release-date") or None,
        tracklist=tracks,
        artist_area=artist.get("area"),
        artist_tags=artist.get("tags", []),
        artist_links=artist.get("links", []),
        album_genres=album_genres,
        deezer_album_id=deezer_id,
    )
    session.merge(row)
    session.commit()
    return row
