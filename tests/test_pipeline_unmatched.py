import httpx
from sqlmodel import SQLModel, Session, create_engine, select
from tastearr.models import UnmatchedItem, Suggestion
from tastearr.schemas import RawAlbum, MBResolution
from tastearr.pipeline import run_refresh


def _s():
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    return Session(eng)


def _fetch(artist="Ghost Artist", album="Ghost Album", **kw):
    def aoty(year):
        return [RawAlbum(source="aoty", rank=1, artist=artist, album=album,
                         score=90, genres=["Rock"], **kw)]
    return {"aoty": aoty}


class NoneMB:
    def resolve(self, artist, album):
        return None
    def artist_genres(self, mbid):
        return []


def test_empty_result_is_parked_no_result():
    with _s() as s:
        res = run_refresh(s, source_fetchers=_fetch(year=2025), mb=NoneMB(), lidarr=None,
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(UnmatchedItem)).one()
        assert row.reason == "no_result" and row.state == "pending"
        assert row.artist_name == "Ghost Artist" and row.album_name == "Ghost Album"
        assert row.artist_key == "ghost artist" and row.year == 2025
        assert row.sources == ["aoty"]
        assert res.unmatched_parked == 1
        assert s.exec(select(Suggestion)).first() is None


class LowConfMB:
    def resolve(self, artist, album):
        return MBResolution(artist_mbid="art-x", artist_name="X",
                            album_mbid="rg-x", confidence="none", mb_score=40)
    def artist_genres(self, mbid):
        return []


def test_low_confidence_is_parked():
    with _s() as s:
        run_refresh(s, source_fetchers=_fetch(), mb=LowConfMB(), lidarr=None,
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(UnmatchedItem)).one()
        assert row.reason == "low_confidence"
        assert s.exec(select(Suggestion)).first() is None


class BoomMB:
    def resolve(self, artist, album):
        raise httpx.HTTPStatusError("503", request=None, response=None)
    def artist_genres(self, mbid):
        return []


def test_resolve_exception_is_not_parked():
    with _s() as s:
        res = run_refresh(s, source_fetchers=_fetch(), mb=BoomMB(), lidarr=None,
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        assert s.exec(select(UnmatchedItem)).first() is None  # transient, not "missing"
        assert res.failed_resolves == 1
        assert res.unmatched_parked == 0


def test_reparking_same_item_merges_not_duplicates():
    with _s() as s:
        run_refresh(s, source_fetchers=_fetch(), mb=NoneMB(), lidarr=None,
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        first = s.exec(select(UnmatchedItem)).one()
        first_seen = first.first_seen
        # second run, same item from a different source
        def multi(year):
            return [RawAlbum(source="pitchfork", rank=3, artist="Ghost Artist",
                             album="Ghost Album", score=88, genres=["Indie"])]
        run_refresh(s, source_fetchers={"aoty": multi}, mb=NoneMB(), lidarr=None,
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        rows = s.exec(select(UnmatchedItem)).all()
        assert len(rows) == 1                          # no duplicate
        assert set(rows[0].sources) == {"aoty", "pitchfork"}
        assert rows[0].first_seen == first_seen        # first_seen preserved
        assert rows[0].last_seen >= first_seen         # last_seen bumped


class GoodMB:
    def resolve(self, artist, album):
        return MBResolution(artist_mbid="art-1", artist_name="Ghost Artist",
                            album_mbid="rg-1", confidence="high", mb_score=100)
    def artist_genres(self, mbid):
        return ["Rock"]


def test_successful_resolve_clears_existing_unmatched():
    with _s() as s:
        # first refresh: MB has nothing -> parked
        run_refresh(s, source_fetchers=_fetch(), mb=NoneMB(), lidarr=None,
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        assert s.exec(select(UnmatchedItem)).one().state == "pending"
        # user created it on MB; next refresh resolves it
        run_refresh(s, source_fetchers=_fetch(), mb=GoodMB(), lidarr=None,
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(UnmatchedItem)).one()
        assert row.state == "resolved" and row.resolved_mbid == "art-1"
        assert s.exec(select(Suggestion)).one().artist_mbid == "art-1"


def test_reparking_does_not_reopen_a_resolved_row():
    # A URL-existence hit resolves an item whose text-resolve still fails; the
    # next refresh must NOT flip it back to pending (no resolved<->pending flap).
    with _s() as s:
        s.add(UnmatchedItem(artist_key="ghost artist", album_key="ghost album",
                            artist_name="Ghost Artist", album_name="Ghost Album",
                            state="resolved", resolved_mbid="rg-1", reason="no_result",
                            sources=["aoty"], source_details=[]))
        s.commit()
        run_refresh(s, source_fetchers=_fetch(), mb=NoneMB(), lidarr=None,
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(UnmatchedItem)).one()
        assert row.state == "resolved" and row.resolved_mbid == "rg-1"


def test_park_stores_detail_url():
    def fetch(year):
        return [RawAlbum(source="aoty", rank=1, artist="Ghost Artist", album="Ghost Album",
                         detail_url="https://www.albumoftheyear.org/album/1")]
    with _s() as s:
        run_refresh(s, source_fetchers={"aoty": fetch}, mb=NoneMB(), lidarr=None,
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(UnmatchedItem)).one()
        assert row.detail_url == "https://www.albumoftheyear.org/album/1"


def test_existence_check_clears_item_when_text_resolve_misses():
    # resolve() returns None (text miss), but the URL existence check finds it on
    # MB -> the item is cleared (resolved), not parked as missing.
    with _s() as s:
        res = run_refresh(s, source_fetchers=_fetch(), mb=NoneMB(), lidarr=None,
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={},
                          existence_check=lambda a, b: "rg-found")
        assert s.exec(select(UnmatchedItem)).first() is None   # not parked
        assert s.exec(select(Suggestion)).first() is None       # no suggestion either
        assert res.unmatched_parked == 0 and res.resolved == 1


def test_existence_check_miss_still_parks():
    with _s() as s:
        res = run_refresh(s, source_fetchers=_fetch(), mb=NoneMB(), lidarr=None,
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={},
                          existence_check=lambda a, b: None)
        row = s.exec(select(UnmatchedItem)).one()
        assert row.reason == "no_result" and res.unmatched_parked == 1


def test_existence_check_also_covers_low_confidence():
    with _s() as s:
        res = run_refresh(s, source_fetchers=_fetch(), mb=LowConfMB(), lidarr=None,
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={},
                          existence_check=lambda a, b: "rg-found")
        assert s.exec(select(UnmatchedItem)).first() is None
        assert res.unmatched_parked == 0 and res.resolved == 1
