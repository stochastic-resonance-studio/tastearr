import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool
from tastearr.main import app
from tastearr.db import get_session
from tastearr.models import Suggestion, AlbumDetail


@pytest.fixture
def client():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(eng)
    with Session(eng) as s:
        s.add(Suggestion(artist_mbid="a0", artist_name="X", album_name="Y", year=2025,
                         genres=["Techno", "Electronic"], state="pending",
                         compatible=True, genre_match_score=0.0, album_mbid="rg0"))
        s.add(Suggestion(artist_mbid="a1", artist_name="X", album_name="Y", year=2025,
                         genres=["Rock"], state="approved",
                         compatible=True, genre_match_score=0.0, album_mbid="rg1"))
        # displayed genre only via album backfill, on a pending row
        s.add(Suggestion(artist_mbid="a2", artist_name="X", album_name="Y", year=2025,
                         genres=[], state="pending",
                         compatible=True, genre_match_score=0.0, album_mbid="rg2"))
        s.add(AlbumDetail(album_mbid="rg2", artist_mbid="a2", tracklist=[],
                          artist_tags=[], artist_links=[], album_genres=["Ambient"]))
        s.commit()

    def _override():
        with Session(eng) as s:
            yield s
    app.dependency_overrides[get_session] = _override
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_genres_distinct_sorted_union_including_backfill(client):
    # all rows: Techno/Electronic/Rock/Ambient
    assert client.get("/api/suggestions/genres").json() == [
        {"macro": "Electronic", "genres": ["Electronic", "Techno"]},
        {"macro": "Rock", "genres": ["Rock"]},
        {"macro": "Ambient", "genres": ["Ambient"]},
    ]


def test_genres_casefold_deduped_prefers_cased_display():
    # different sources tag with different casing; the picker should show each
    # genre once, preferring a cased form, sorted case-insensitively.
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(eng)
    with Session(eng) as s:
        s.add(Suggestion(artist_mbid="c0", artist_name="X", album_name="Y", year=2025,
                         genres=["2 Tone", "2 tone", "electronic", "Electronic", "AOR"],
                         state="pending", compatible=True, genre_match_score=0.0, album_mbid=""))
        s.commit()

    def _override():
        with Session(eng) as s:
            yield s
    app.dependency_overrides[get_session] = _override
    try:
        out = TestClient(app).get("/api/suggestions/genres").json()
    finally:
        app.dependency_overrides.clear()
    assert out == [
        {"macro": "Electronic", "genres": ["Electronic"]},
        {"macro": "Reggae/Dub", "genres": ["2 Tone"]},
        {"macro": "Other", "genres": ["AOR"]},
    ]


def test_genres_filtered_by_state(client):
    # pending excludes Rock (approved), includes Ambient (backfill on a pending row)
    assert client.get("/api/suggestions/genres?state=pending").json() == [
        {"macro": "Electronic", "genres": ["Electronic", "Techno"]},
        {"macro": "Ambient", "genres": ["Ambient"]},
    ]
    assert client.get("/api/suggestions/genres?state=approved").json() == [
        {"macro": "Rock", "genres": ["Rock"]},
    ]
