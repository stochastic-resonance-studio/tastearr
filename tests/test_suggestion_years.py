import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool
from tastearr.main import app
from tastearr.db import get_session
from tastearr.models import Suggestion


@pytest.fixture
def client():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(eng)
    with Session(eng) as s:
        for i, (y, st) in enumerate([(2026, "pending"), (2020, "pending"), (2020, "approved")]):
            s.add(Suggestion(artist_mbid=f"a{i}", artist_name="X", album_name="Y",
                             year=y, sources=["aoty"], rank=1, score=0.0, confidence="high",
                             genres=[], genre_match_score=0.0, compatible=True, state=st))
        s.commit()

    def _override():
        with Session(eng) as s:
            yield s

    app.dependency_overrides[get_session] = _override
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_years_distinct_sorted_desc(client):
    assert client.get("/api/suggestions/years").json() == [2026, 2020]


def test_years_filtered_by_state(client):
    assert client.get("/api/suggestions/years?state=approved").json() == [2020]
    assert client.get("/api/suggestions/years?state=pending").json() == [2026, 2020]
