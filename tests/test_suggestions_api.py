import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine, select
from sqlalchemy.pool import StaticPool
from tastearr.main import app
from tastearr.db import get_session
from tastearr.models import Suggestion, BannedArtist, AlbumDetail


@pytest.fixture
def client():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(eng)
    def _override():
        with Session(eng) as s:
            yield s
    app.dependency_overrides[get_session] = _override
    with Session(eng) as s:
        s.add(Suggestion(artist_mbid="m1", artist_name="A", album_name="X", year=2025,
                         compatible=True, genre_match_score=5, state="pending"))
        s.add(Suggestion(artist_mbid="m2", artist_name="B", album_name="Y", year=2024,
                         compatible=False, genre_match_score=1, state="pending"))
        s.commit()
    yield TestClient(app), eng
    app.dependency_overrides.clear()


def test_list_and_filter(client):
    c, _ = client
    all_rows = c.get("/api/suggestions").json()
    assert len(all_rows) == 2
    compat = c.get("/api/suggestions?compatible=true").json()
    assert len(compat) == 1 and compat[0]["artist_mbid"] == "m1"


def test_sort_by_match_desc(client):
    c, _ = client
    rows = c.get("/api/suggestions?sort=match").json()
    assert rows[0]["genre_match_score"] >= rows[1]["genre_match_score"]


def test_ban_inserts_banned_artist(client):
    c, eng = client
    sid = c.get("/api/suggestions").json()[0]["id"]
    assert c.post(f"/api/suggestions/{sid}/ban").status_code == 200
    with Session(eng) as s:
        assert s.exec(select(Suggestion).where(Suggestion.id == sid)).one().state == "banned"
        assert s.exec(select(BannedArtist)).first() is not None


def test_bulk_approve(client):
    c, eng = client
    ids = [r["id"] for r in c.get("/api/suggestions").json()]
    r = c.post("/api/suggestions/bulk", json={"ids": ids, "action": "approve"})
    assert r.status_code == 200
    with Session(eng) as s:
        assert all(x.state == "approved" for x in s.exec(select(Suggestion)).all())


def test_approve_remove_reset_transitions(client):
    c, eng = client
    sid = c.get("/api/suggestions").json()[0]["id"]

    # Test approve
    r = c.post(f"/api/suggestions/{sid}/approve")
    assert r.status_code == 200
    with Session(eng) as s:
        row = s.get(Suggestion, sid)
        assert row.state == "approved"
        assert row.decided_at is not None

    # Test remove
    r = c.post(f"/api/suggestions/{sid}/remove")
    assert r.status_code == 200
    with Session(eng) as s:
        row = s.get(Suggestion, sid)
        assert row.state == "removed"

    # Test reset
    r = c.post(f"/api/suggestions/{sid}/reset")
    assert r.status_code == 200
    with Session(eng) as s:
        row = s.get(Suggestion, sid)
        assert row.state == "pending"


def test_bad_action_returns_400(client):
    c, _ = client
    sid = c.get("/api/suggestions").json()[0]["id"]
    r = c.post(f"/api/suggestions/{sid}/frobnicate")
    assert r.status_code == 400


def test_unknown_id_returns_404(client):
    c, _ = client
    r = c.post("/api/suggestions/999999/approve")
    assert r.status_code == 404


def test_sort_rank_ascending(client):
    c, eng = client
    ids = [r["id"] for r in c.get("/api/suggestions").json()]

    # Set distinct ranks
    with Session(eng) as s:
        s.get(Suggestion, ids[0]).rank = 5
        s.get(Suggestion, ids[1]).rank = 1
        s.commit()

    rows = c.get("/api/suggestions?sort=rank").json()
    assert rows[0]["rank"] <= rows[1]["rank"]
    assert rows[0]["rank"] == 1  # m2 (ids[1]) should come first
    assert rows[1]["rank"] == 5  # m1 (ids[0]) should come second


def test_sort_year_descending(client):
    c, _ = client
    rows = c.get("/api/suggestions?sort=year").json()
    assert rows[0]["year"] >= rows[1]["year"]
    assert rows[0]["year"] == 2025  # m1 (newer) should come first
    assert rows[1]["year"] == 2024  # m2 (older) should come second


def test_downloaded_hidden_by_default_shown_with_flag(client):
    # Tag one existing row as downloaded (already in library) and one as wanted.
    c, eng = client
    ids = [r["id"] for r in c.get("/api/suggestions").json()]
    with Session(eng) as s:
        dl, want = s.get(Suggestion, ids[0]), s.get(Suggestion, ids[1])
        dl.lidarr_state = "downloaded"
        want.lidarr_state = "wanted"
        s.add(dl); s.add(want); s.commit()
        dl_id, want_id = dl.id, want.id

    # default (hide_downloaded): downloaded hidden, wanted still visible
    default_ids = {r["id"] for r in c.get("/api/suggestions").json()}
    assert dl_id not in default_ids and want_id in default_ids
    # hide_owned: BOTH downloaded and wanted hidden
    owned_hidden = {r["id"] for r in c.get("/api/suggestions?lidarr_view=hide_owned").json()}
    assert dl_id not in owned_hidden and want_id not in owned_hidden
    # show_all: everything reappears, and the payload carries the tag
    shown = c.get("/api/suggestions?lidarr_view=show_all").json()
    shown_ids = {r["id"] for r in shown}
    assert dl_id in shown_ids and want_id in shown_ids
    assert next(r for r in shown if r["id"] == dl_id)["lidarr_state"] == "downloaded"


def test_list_backfills_genres_from_release_group(client):
    # a suggestion whose artist had no genres gets release-group genres (warmed to
    # AlbumDetail) merged into its displayed genres.
    c, eng = client
    ids = [r["id"] for r in c.get("/api/suggestions").json()]
    with Session(eng) as s:
        row = s.get(Suggestion, ids[0])
        row.genres = []
        row.album_mbid = "rg-genre"
        s.add(row)
        s.add(AlbumDetail(album_mbid="rg-genre", album_genres=["post-punk", "art rock"]))
        s.commit()
        rid = row.id

    got = next(r for r in c.get("/api/suggestions").json() if r["id"] == rid)
    assert set(got["genres"]) == {"post-punk", "art rock"}


def test_downloaded_not_hidden_on_non_pending_tabs(client):
    # Hide-downloaded is a discovery convenience; an approved pick that Lidarr later
    # downloads must still show on the Approved tab (else it silently vanishes).
    c, eng = client
    ids = [r["id"] for r in c.get("/api/suggestions").json()]
    with Session(eng) as s:
        row = s.get(Suggestion, ids[0])
        row.state = "approved"
        row.lidarr_state = "downloaded"
        s.add(row); s.commit()
        approved_id = row.id

    shown = {r["id"] for r in c.get("/api/suggestions?state=approved").json()}
    assert approved_id in shown   # visible without show_in_library on the approved tab


def test_sort_created_newest_first(client):
    # "Recently added" — newest created_at first, so a fresh refresh's new
    # discoveries surface at the top regardless of release year.
    from datetime import datetime, timezone
    c, eng = client
    ids = [r["id"] for r in c.get("/api/suggestions").json()]
    with Session(eng) as s:
        first, second = s.get(Suggestion, ids[0]), s.get(Suggestion, ids[1])
        # `first` discovered long ago, `second` added by the latest refresh
        first.created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        second.created_at = datetime(2026, 8, 24, tzinfo=timezone.utc)
        s.add(first); s.add(second); s.commit()
        newest_id = second.id

    rows = c.get("/api/suggestions?sort=created").json()
    assert rows[0]["id"] == newest_id   # most recently added is first


def test_sort_release_uses_album_detail_date(client):
    # Two suggestions in the SAME year but with different full release dates: the
    # release sort must order by the AlbumDetail date, finer than year alone.
    c, eng = client
    ids = [r["id"] for r in c.get("/api/suggestions").json()]
    with Session(eng) as s:
        older, newer = s.get(Suggestion, ids[0]), s.get(Suggestion, ids[1])
        older.year = newer.year = 2025
        older.album_mbid, newer.album_mbid = "rg-older", "rg-newer"
        s.add(AlbumDetail(album_mbid="rg-older", release_date="2025-01-10"))
        s.add(AlbumDetail(album_mbid="rg-newer", release_date="2025-11-30"))
        s.commit()

    rows = c.get("/api/suggestions?sort=release").json()
    assert rows[0]["album_mbid"] == "rg-newer"   # later date first
    assert rows[1]["album_mbid"] == "rg-older"
    assert rows[0]["release_date"] == "2025-11-30"


def test_release_date_included_in_payload_and_null_when_unwarmed(client):
    # No AlbumDetail rows seeded → payload carries release_date=null, not absent.
    c, _ = client
    rows = c.get("/api/suggestions").json()
    assert all("release_date" in r and r["release_date"] is None for r in rows)


def test_sort_release_falls_back_to_year_when_no_detail(client):
    # A dated 2024 row must still sort after an un-warmed 2025 row: the year
    # fallback keeps un-warmed rows in the right neighbourhood.
    c, eng = client
    ids = [r["id"] for r in c.get("/api/suggestions").json()]
    with Session(eng) as s:
        s.get(Suggestion, ids[0]).year = 2025            # m1: no AlbumDetail
        older = s.get(Suggestion, ids[1])
        older.year = 2024
        older.album_mbid = "rg-2024"
        s.add(AlbumDetail(album_mbid="rg-2024", release_date="2024-06-01"))
        s.commit()

    rows = c.get("/api/suggestions?sort=release").json()
    assert rows[0]["year"] == 2025 and rows[1]["year"] == 2024


def test_filter_by_state_source_year_confidence(client):
    c, _ = client

    # Filter by state=pending (both seeded as pending)
    rows = c.get("/api/suggestions?state=pending").json()
    assert len(rows) == 2

    # Filter by year=2025 (only m1)
    rows = c.get("/api/suggestions?year=2025").json()
    assert len(rows) == 1
    assert rows[0]["year"] == 2025

    # Filter by compatible=false (only m2)
    rows = c.get("/api/suggestions?compatible=false").json()
    assert len(rows) == 1
    assert rows[0]["compatible"] is False


def _seed_detail_row(eng):
    with Session(eng) as s:
        s.add(Suggestion(artist_mbid="art-1", artist_name="Artist One",
                         album_name="Album One", year=2025, state="pending",
                         album_mbid="rg-1"))
        s.commit()


def _rid_for_art1(c):
    rows = c.get("/api/suggestions").json()
    return next(r["id"] for r in rows if r["artist_mbid"] == "art-1")


def test_detail_endpoint_composes_payload(client):
    # NOTE: the detail endpoint is DB-only (see AD Task 2) — it never calls
    # MusicBrainz. This test seeds the persisted AlbumDetail row directly to
    # verify the endpoint composes its payload from the cache.
    c, eng = client
    _seed_detail_row(eng)
    with Session(eng) as s:
        s.add(AlbumDetail(album_mbid="rg-1", artist_mbid="art-1", release_date="2025-03-14",
                          tracklist=[{"position": 1, "title": "Opener", "length_ms": 210000}],
                          artist_area="United States", artist_tags=["indie rock"], artist_links=[]))
        s.commit()
    rid = _rid_for_art1(c)
    d = c.get(f"/api/suggestions/{rid}/detail").json()
    assert d["album_mbid"] == "rg-1" and d["release_date"] == "2025-03-14"
    assert d["tracklist"][0]["title"] == "Opener"
    assert d["artist"]["area"] == "United States" and d["artist"]["tags"] == ["indie rock"]


def test_detail_unknown_id_404(client):
    c, _ = client
    assert c.get("/api/suggestions/999999/detail").status_code == 404


def test_detail_miss_degrades_to_empty(client):
    # No AlbumDetail row persisted yet → endpoint must not error or reach out
    # to MusicBrainz; it degrades to an empty payload (a warm is enqueued).
    c, eng = client
    _seed_detail_row(eng)
    rid = _rid_for_art1(c)
    r = c.get(f"/api/suggestions/{rid}/detail")
    assert r.status_code == 200  # never 500
    body = r.json()
    assert body["tracklist"] == [] and body["artist"]["tags"] == []


def test_reset_unbans_artist(client):
    from sqlmodel import Session, select
    from tastearr.models import Suggestion, BannedArtist
    c, eng = client
    with Session(eng) as s:
        s.add(Suggestion(artist_mbid="bx", artist_name="B", album_name="A", year=2025, state="banned"))
        s.add(BannedArtist(artist_mbid="bx", artist_name="B"))
        s.commit()
        sid = s.exec(select(Suggestion).where(Suggestion.artist_mbid == "bx")).one().id
    assert c.post(f"/api/suggestions/{sid}/reset").status_code == 200
    with Session(eng) as s:
        assert s.exec(select(Suggestion).where(Suggestion.id == sid)).one().state == "pending"
        assert s.get(BannedArtist, "bx") is None  # unbanned


def test_filter_by_genres_or_over_displayed_genres(client):
    c, eng = client
    with Session(eng) as s:
        s.add(Suggestion(artist_mbid="g1", artist_name="A", album_name="X", year=2025,
                         genres=["Techno", "Electronic"], state="pending",
                         compatible=True, genre_match_score=1, album_mbid="rg-g1"))
        s.add(Suggestion(artist_mbid="g2", artist_name="B", album_name="Y", year=2025,
                         genres=["Rock"], state="pending",
                         compatible=True, genre_match_score=1, album_mbid="rg-g2"))
        # g3 has the genre ONLY via album_genres backfill (not on the Suggestion)
        s.add(Suggestion(artist_mbid="g3", artist_name="C", album_name="Z", year=2025,
                         genres=[], state="pending",
                         compatible=True, genre_match_score=1, album_mbid="rg-g3"))
        s.add(AlbumDetail(album_mbid="rg-g3", artist_mbid="g3", tracklist=[],
                          artist_tags=[], artist_links=[], album_genres=["Ambient"]))
        s.commit()

    def mbids(qs):
        return sorted(r["artist_mbid"] for r in c.get(qs).json())

    # OR across two genres
    assert mbids("/api/suggestions?genres=Techno,Rock") == ["g1", "g2"]
    # matches a genre that comes only from album_genres backfill
    assert mbids("/api/suggestions?genres=Ambient") == ["g3"]
    # casefold-insensitive
    assert mbids("/api/suggestions?genres=techno") == ["g1"]
    # blank/absent -> unfiltered (all pending rows incl. the fixture's m1/m2)
    assert set(mbids("/api/suggestions?genres=")) >= {"g1", "g2", "g3"}
    # legacy single genre= still works
    assert mbids("/api/suggestions?genre=Rock") == ["g2"]


def test_filter_by_macros_matches_children(client):
    c, eng = client
    with Session(eng) as s:
        s.add(Suggestion(artist_mbid="mk1", artist_name="A", album_name="X", year=2025,
                         genres=["Techno"], state="pending", compatible=True,
                         genre_match_score=1, album_mbid="rg-mk1"))
        s.add(Suggestion(artist_mbid="mk2", artist_name="B", album_name="Y", year=2025,
                         genres=["Boom Bap"], state="pending", compatible=True,
                         genre_match_score=1, album_mbid="rg-mk2"))
        s.commit()

    def mbids(qs):
        return sorted(r["artist_mbid"] for r in c.get(qs).json())

    # macro matches a child not literally named "electronic"
    assert mbids("/api/suggestions?macros=Electronic") == ["mk1"]
    # macros OR genres combine
    assert mbids("/api/suggestions?macros=Electronic&genres=Boom Bap") == ["mk1", "mk2"]
    # blank -> unfiltered (includes the fixture's m1/m2 and these)
    assert set(mbids("/api/suggestions?macros=")) >= {"mk1", "mk2"}


def test_stats_counts(client):
    from sqlmodel import Session
    from tastearr.models import Suggestion
    c, eng = client
    with Session(eng) as s:
        for st in ["pending", "pending", "approved", "banned"]:
            s.add(Suggestion(artist_mbid=f"m{st}{__import__('uuid').uuid4().hex[:6]}",
                             artist_name="x", album_name="y", year=2025, state=st))
        s.commit()
    d = c.get("/api/stats").json()
    assert d["pending"] >= 2 and d["approved"] >= 1 and d["banned"] >= 1 and "removed" in d
