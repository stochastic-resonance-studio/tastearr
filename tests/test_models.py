# tests/test_models.py
from sqlmodel import SQLModel, Session, create_engine, select
from tastearr.models import Suggestion


def _mem_session():
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    return Session(eng)


def test_suggestion_json_roundtrip():
    with _mem_session() as s:
        s.add(Suggestion(artist_mbid="m1", artist_name="A", album_name="B",
                         year=2025, sources=["aoty"], genres=["Rock", "Punk"]))
        s.commit()
        got = s.exec(select(Suggestion)).one()
        assert got.sources == ["aoty"]
        assert got.genres == ["Rock", "Punk"]
        assert got.state == "pending"


def test_suggestion_new_fields_default_and_roundtrip():
    with _mem_session() as s:
        s.add(Suggestion(artist_mbid="m", artist_name="A", album_name="B", year=2025,
                         album_mbid="alb-1",
                         source_details=[{"source": "aoty", "rank": 1, "score": 91.0}]))
        s.commit()
        got = s.exec(select(Suggestion)).one()
        assert got.album_mbid == "alb-1"
        assert got.source_details == [{"source": "aoty", "rank": 1, "score": 91.0}]
