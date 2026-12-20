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
        rows = [
            (["aoty", "pitchfork"], "pending"),
            (["consequence"], "pending"),
            (["bandcamp"], "approved"),
        ]
        for i, (srcs, st) in enumerate(rows):
            s.add(Suggestion(artist_mbid=f"a{i}", artist_name="X", album_name="Y",
                             year=2025, sources=srcs, rank=1, score=0.0, confidence="high",
                             genres=[], genre_match_score=0.0, compatible=True, state=st))
        s.commit()

    def _override():
        with Session(eng) as s:
            yield s

    app.dependency_overrides[get_session] = _override
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_sources_distinct_sorted_union_of_lists(client):
    # union across the JSON source lists of ALL rows, sorted
    assert client.get("/api/suggestions/sources").json() == \
        ["aoty", "bandcamp", "consequence", "pitchfork"]


def test_sources_filtered_by_state(client):
    # a since-disabled source's leftover results still surface as long as the row
    # exists in that state — that's the whole point of a data-driven filter
    assert client.get("/api/suggestions/sources?state=pending").json() == \
        ["aoty", "consequence", "pitchfork"]
    assert client.get("/api/suggestions/sources?state=approved").json() == ["bandcamp"]
