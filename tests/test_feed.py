import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool
from tastearr.main import app
from tastearr.db import get_session
from tastearr.models import Suggestion, BannedArtist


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
        s.add(Suggestion(artist_mbid="ok", artist_name="Keep", album_name="A",
                         year=2025, state="approved"))
        s.add(Suggestion(artist_mbid="pend", artist_name="No", album_name="B",
                         year=2025, state="pending"))
        s.add(Suggestion(artist_mbid="ban", artist_name="Banned", album_name="C",
                         year=2025, state="approved"))
        s.add(BannedArtist(artist_mbid="ban", artist_name="Banned"))
        s.commit()
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_feed_only_approved_not_banned(client):
    data = client.get("/artists.json").json()
    assert data == [{"MusicBrainzId": "ok", "ArtistName": "Keep"}]
