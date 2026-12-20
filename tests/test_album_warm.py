import pytest
from sqlmodel import SQLModel, Session, create_engine
from fastapi.testclient import TestClient

from tastearr import album_detail, warm
from tastearr.models import AlbumDetail, Suggestion
from tastearr.main import app


class FakeMB:
    def release_group_detail(self, mbid):
        return {"first-release-date": "2001-05-01", "genres": [{"name": "post-punk"}]}
    def tracklist(self, mbid):
        return [{"position": 1, "title": "Track", "length_ms": 1000}]
    def artist_detail(self, mbid):
        return {"area": "UK", "tags": ["rock"], "links": [{"label": "MB", "url": "u"}]}


class BoomMB(FakeMB):
    def tracklist(self, mbid):
        raise RuntimeError("mb down")


def _s():
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    return Session(eng)


def _sugg(session, **kw):
    row = Suggestion(artist_mbid=kw.get("artist_mbid", "art-1"), artist_name="A",
                     album_name="B", year=2001, sources=["aoty"], rank=1, score=0.0,
                     confidence="high", genres=[], genre_match_score=0.0, compatible=True,
                     state="pending", album_mbid=kw.get("album_mbid", "rg-1"))
    session.add(row); session.commit(); session.refresh(row)
    return row


def test_fetch_and_store_persists_deezer_id_and_payload_round_trips(monkeypatch):
    monkeypatch.setattr(album_detail.album_enrich, "deezer_album_id", lambda a, b: 777)
    with _s() as s:
        row = album_detail.fetch_and_store(s, FakeMB(), "rg-1", "art-1", "A", "B")
        assert row.release_date == "2001-05-01" and row.tracklist[0]["title"] == "Track"
        assert row.deezer_album_id == 777
        p = album_detail.to_payload(s.get(AlbumDetail, "rg-1"))
        assert p["deezer_album_id"] == 777
        assert p["album_genres"] == ["post-punk"] and p["warming"] is False


def test_fetch_and_store_deezer_miss_persists_mb_detail_with_none(monkeypatch):
    monkeypatch.setattr(album_detail.album_enrich, "deezer_album_id", lambda a, b: None)
    with _s() as s:
        row = album_detail.fetch_and_store(s, FakeMB(), "rg-2", "art-1", "A", "B")
        assert row.deezer_album_id is None
        assert s.get(AlbumDetail, "rg-2").release_date == "2001-05-01"  # MB detail still persisted


def test_fetch_and_store_does_not_persist_on_mb_error():
    with _s() as s:
        with pytest.raises(RuntimeError):
            album_detail.fetch_and_store(s, BoomMB(), "rg-1", "art-1")
        assert s.get(AlbumDetail, "rg-1") is None


def test_empty_payload_shape():
    p = album_detail.empty_payload("art-1", "rg-1")
    assert p == {"artist_mbid": "art-1", "album_mbid": "rg-1", "release_date": None,
                 "tracklist": [], "artist": {"area": None, "tags": [], "links": []},
                 "album_genres": [], "deezer_album_id": None, "warming": False}
    assert album_detail.empty_payload("a", "b", warming=True)["warming"] is True


def test_warm_one_stores_and_skips(monkeypatch):
    monkeypatch.setattr(album_detail.album_enrich, "deezer_album_id", lambda a, b: None)
    with _s() as s:
        row = _sugg(s, album_mbid="rg-9", artist_mbid="art-9")
        warm._warm_one(s, FakeMB(), row.id)
        assert s.get(AlbumDetail, "rg-9") is not None
        # second call is a no-op (already cached) — a BoomMB would raise if it fetched
        warm._warm_one(s, BoomMB(), row.id)
        # a suggestion with no album_mbid is skipped
        noalb = _sugg(s, album_mbid="", artist_mbid="art-0")
        warm._warm_one(s, BoomMB(), noalb.id)  # must not raise


def test_paused_reflects_refresh_and_backfill(monkeypatch):
    import tastearr.runner as runner
    runner.STATUS["running"] = False
    runner.BACKFILL["running"] = False
    assert warm._paused() is False
    runner.STATUS["running"] = True
    try:
        assert warm._paused() is True
    finally:
        runner.STATUS["running"] = False


def test_enqueue_and_pop():
    warm._queue.clear()
    warm._priority.clear()
    warm.enqueue([1, 2, 2, 3])
    popped = set()
    while True:
        v = warm._pop()
        if v is None:
            break
        popped.add(v)
    assert popped == {1, 2, 3}


def test_priority_items_drain_before_the_bulk_backlog():
    warm._queue.clear()
    warm._priority.clear()
    warm.enqueue([10, 11, 12])              # bulk backfill
    warm.enqueue([99], priority=True)       # a viewed item
    assert warm._pop() == 99                # priority first, regardless of set order
    rest = set()
    while (v := warm._pop()) is not None:
        rest.add(v)
    assert rest == {10, 11, 12}


def test_drain_warms_all_queued_with_one_shared_mb(monkeypatch):
    monkeypatch.setattr(album_detail.album_enrich, "deezer_album_id", lambda a, b: None)
    with _s() as s:
        r1 = _sugg(s, album_mbid="rg-a", artist_mbid="art-a")
        r2 = _sugg(s, album_mbid="rg-b", artist_mbid="art-b")
        warm._queue.clear()
        warm.enqueue([r1.id, r2.id])
        warm._drain(s, FakeMB())  # one mb instance drains the whole backlog
        assert s.get(AlbumDetail, "rg-a") is not None
        assert s.get(AlbumDetail, "rg-b") is not None
        assert warm._pop() is None  # queue fully drained


def test_drain_stops_and_requeues_when_paused(monkeypatch):
    import tastearr.runner as runner
    with _s() as s:
        r1 = _sugg(s, album_mbid="rg-c", artist_mbid="art-c")
        warm._queue.clear()
        warm.enqueue([r1.id])
        runner.STATUS["running"] = True
        try:
            warm._drain(s, FakeMB())  # paused -> no fetch
            assert s.get(AlbumDetail, "rg-c") is None
            assert warm._pop() == r1.id  # still queued
        finally:
            runner.STATUS["running"] = False


def test_enqueue_unwarmed_queues_only_resolved_rows_missing_detail():
    with _s() as s:
        warm._queue.clear()
        warmed = _sugg(s, album_mbid="rg-warm", artist_mbid="art-1")
        cold = _sugg(s, album_mbid="rg-cold", artist_mbid="art-2")
        _sugg(s, album_mbid="", artist_mbid="art-3")  # unresolved → nothing to warm
        album_detail.fetch_and_store(s, FakeMB(), "rg-warm", "art-1")  # warmed already

        n = warm.enqueue_unwarmed(s)

        popped = set()
        while (v := warm._pop()) is not None:
            popped.add(v)
        assert popped == {cold.id}          # only the resolved-but-cold row
        assert n == 1
        assert warmed.id not in popped      # already-warmed row not re-queued


def test_backfill_deezer_ids_fills_null_rows(monkeypatch):
    monkeypatch.setattr(warm.album_enrich, "deezer_album_id", lambda a, b: 555)
    with _s() as s:
        _sugg(s, album_mbid="rg-bf", artist_mbid="art-bf")
        s.add(AlbumDetail(album_mbid="rg-bf", artist_mbid="art-bf",
                          release_date="2001-01-01", tracklist=[],
                          artist_area="UK", artist_tags=[], artist_links=[]))
        s.commit()
        n = warm.backfill_deezer_ids(s, sleep=0)
        assert n == 1
        assert s.get(AlbumDetail, "rg-bf").deezer_album_id == 555
        # idempotent: a second pass finds nothing NULL to fill
        assert warm.backfill_deezer_ids(s, sleep=0) == 0


def test_backfill_deezer_ids_skips_rows_without_a_suggestion(monkeypatch):
    monkeypatch.setattr(warm.album_enrich, "deezer_album_id", lambda a, b: 999)
    with _s() as s:
        s.add(AlbumDetail(album_mbid="rg-orphan", artist_mbid="art-x",
                          release_date=None, tracklist=[],
                          artist_area=None, artist_tags=[], artist_links=[]))
        s.commit()
        assert warm.backfill_deezer_ids(s, sleep=0) == 0
        assert s.get(AlbumDetail, "rg-orphan").deezer_album_id is None


def test_backfill_deezer_ids_stops_when_paused(monkeypatch):
    monkeypatch.setattr(warm, "_paused", lambda: True)
    monkeypatch.setattr(warm.album_enrich, "deezer_album_id", lambda a, b: 555)
    with _s() as s:
        _sugg(s, album_mbid="rg-paused", artist_mbid="art-paused")
        s.add(AlbumDetail(album_mbid="rg-paused", artist_mbid="art-paused",
                          release_date="2001-01-01", tracklist=[],
                          artist_area="UK", artist_tags=[], artist_links=[]))
        s.commit()
        n = warm.backfill_deezer_ids(s, sleep=0)
        assert n == 0
        assert s.get(AlbumDetail, "rg-paused").deezer_album_id is None


def test_warm_endpoint_enqueues(monkeypatch):
    # warm_details has no DB dependency; bare TestClient(app) skips lifespan, so
    # no override is needed. Monkeypatch the module attribute the route calls.
    seen = {}
    monkeypatch.setattr(warm, "enqueue", lambda ids: seen.update(ids=list(ids)))
    r = TestClient(app).post("/api/detail/warm", json={"ids": [5, 6]})
    assert r.json() == {"queued": 2}
    assert seen["ids"] == [5, 6]
