import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool

from tastearr.main import app
from tastearr.db import get_session
from tastearr.models import Suggestion, AlbumDetail
import tastearr.routers.suggestions as sugg_mod


@pytest.fixture
def ctx():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(eng)

    def _override():
        with Session(eng) as s:
            yield s

    app.dependency_overrides[get_session] = _override
    yield eng
    app.dependency_overrides.clear()


def _add_sugg(eng, **kw):
    with Session(eng) as s:
        row = Suggestion(artist_mbid=kw.get("artist_mbid", "art-1"), artist_name="A",
                         album_name="B", year=2001, sources=["aoty"], rank=1, score=0.0,
                         confidence="high", genres=[], genre_match_score=0.0, compatible=True,
                         state="pending", album_mbid=kw.get("album_mbid", "rg-1"))
        s.add(row); s.commit(); s.refresh(row)
        return row.id


def test_detail_returns_cached_without_enqueue(ctx, monkeypatch):
    sid = _add_sugg(ctx, album_mbid="rg-1", artist_mbid="art-1")
    with Session(ctx) as s:
        s.add(AlbumDetail(album_mbid="rg-1", artist_mbid="art-1", release_date="2001-05-01",
                          tracklist=[{"position": 1, "title": "T", "length_ms": 1}],
                          artist_area="UK", artist_tags=["rock"], artist_links=[]))
        s.commit()
    called = {"n": 0}
    monkeypatch.setattr(sugg_mod.warm, "enqueue", lambda ids, priority=False: called.__setitem__("n", called["n"] + 1))
    body = TestClient(app).get(f"/api/suggestions/{sid}/detail").json()
    assert body["release_date"] == "2001-05-01" and body["tracklist"][0]["title"] == "T"
    assert body["artist"]["area"] == "UK"
    assert body["warming"] is False  # cached row is not warming
    assert called["n"] == 0  # cached → no warm enqueued


def test_detail_miss_returns_empty_warming_and_enqueues(ctx, monkeypatch):
    sid = _add_sugg(ctx, album_mbid="rg-2", artist_mbid="art-2")
    seen = {}
    monkeypatch.setattr(sugg_mod.warm, "enqueue", lambda ids, priority=False: seen.update(ids=list(ids), priority=priority))
    body = TestClient(app).get(f"/api/suggestions/{sid}/detail").json()
    assert body == {"artist_mbid": "art-2", "album_mbid": "rg-2", "release_date": None,
                    "tracklist": [], "artist": {"area": None, "tags": [], "links": []},
                    "album_genres": [], "deezer_album_id": None, "warming": True}
    assert seen["ids"] == [sid]
    assert seen["priority"] is True   # a viewed item jumps ahead of the backfill


def test_detail_no_album_mbid_is_not_warming_and_does_not_enqueue(ctx, monkeypatch):
    sid = _add_sugg(ctx, album_mbid="", artist_mbid="art-3")
    called = {"n": 0}
    monkeypatch.setattr(sugg_mod.warm, "enqueue", lambda ids, priority=False: called.__setitem__("n", called["n"] + 1))
    body = TestClient(app).get(f"/api/suggestions/{sid}/detail").json()
    assert body["warming"] is False  # nothing to fetch → don't poll forever
    assert called["n"] == 0  # no album to warm → no enqueue


def test_detail_404_for_missing_suggestion(ctx):
    assert TestClient(app).get("/api/suggestions/999/detail").status_code == 404
