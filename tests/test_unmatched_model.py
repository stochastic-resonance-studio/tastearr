from sqlmodel import SQLModel, Session, create_engine, select
from tastearr.models import UnmatchedItem


def _s():
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    return Session(eng)


def test_unmatched_item_defaults_and_persists():
    with _s() as s:
        s.add(UnmatchedItem(
            artist_key="artist one", album_key="album one",
            artist_name="Artist One", album_name="Album One",
            year=2025, sources=["aoty"], source_details=[{"source": "aoty", "rank": 1, "score": 90}],
            reason="no_result"))
        s.commit()
        row = s.exec(select(UnmatchedItem)).one()
        assert row.id is not None
        assert row.state == "pending"          # default
        assert row.submitted_at is None
        assert row.resolved_mbid is None
        assert row.first_seen is not None and row.last_seen is not None
        assert row.sources == ["aoty"]
