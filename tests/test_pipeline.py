from datetime import datetime, timezone
from sqlmodel import SQLModel, Session, create_engine, select
from tastearr.models import Suggestion, BannedArtist
from tastearr.schemas import RawAlbum, MBResolution
from tastearr.pipeline import run_refresh
from tastearr.clients.lidarr import LidarrArtist
from tastearr.profile import LOVE_BONUS_DEFAULT


class FakeMB:
    def resolve(self, artist, album):
        table = {("Artist One", "Album One"): MBResolution(
            artist_mbid="art-1", artist_name="Artist One", album_mbid="rg-1",
            confidence="high", mb_score=100)}
        return table.get((artist, album))
    def artist_genres(self, mbid):
        return ["Rock"]


class FakeLidarr:
    def get_library(self):
        from tastearr.clients.lidarr import LidarrArtist
        return [LidarrArtist(foreign_artist_id="owned-x", artist_name="Owned", genres=["Rock"])]

    def get_album_states(self):
        return {}


def _s():
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    return Session(eng)


def _fetchers():
    def aoty(year):
        return [RawAlbum(source="aoty", rank=1, artist="Artist One",
                         album="Album One", score=91, genres=["Post-Punk"])]
    return {"aoty": aoty}


def test_refresh_reports_live_progress_and_logs(caplog):
    """run_refresh feeds a live-progress dict and emits per-source + resolution
    heartbeat log lines (which the Activity UI renders and /api/refresh/status
    surfaces), so a long run is observable mid-flight, not just at the end."""
    import logging

    with _s() as s:
        prog: dict = {}
        with caplog.at_level(logging.INFO, logger="tastearr.pipeline"):
            run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=None,
                        years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={}, progress=prog)
        # progress dict walked scraping -> resolving -> done
        assert prog["phase"] == "done"
        assert prog["scraped"] == 1
        assert prog["resolve_total"] == 1 and prog["resolve_done"] == 1
        assert prog["upserted"] == 1
        msgs = " ".join(r.getMessage() for r in caplog.records)
        assert "scraping aoty" in msgs           # per-source start line
        assert "aoty: 1 albums" in msgs          # per-source summary line
        assert "resolving 1 albums" in msgs      # resolution phase marker
        assert "resolved 1/1" in msgs            # resolution heartbeat (done==total)


def test_refresh_creates_pending_and_scores():
    with _s() as s:
        res = run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarr(),
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(Suggestion)).one()
        assert row.state == "pending" and row.artist_mbid == "art-1"
        assert row.compatible is True and row.genre_match_score == 1.0  # Rock owned once
        assert set(row.genres) >= {"Rock", "Post-Punk"}
        assert res.suggestions_upserted == 1


def test_refresh_skips_album_when_mb_resolve_errors():
    """A transient MusicBrainz failure on one album must not abort the whole
    refresh — the other album still resolves and is committed."""
    import httpx

    class FlakyMB:
        def resolve(self, artist, album):
            if album == "Boom Album":
                raise httpx.HTTPStatusError("503", request=None, response=None)
            return MBResolution(artist_mbid="art-1", artist_name="Artist One",
                                album_mbid="rg-1", confidence="high", mb_score=100)
        def artist_genres(self, mbid):
            return ["Rock"]

    def fetchers():
        def aoty(year):
            return [RawAlbum(source="aoty", rank=1, artist="Boom Artist", album="Boom Album"),
                    RawAlbum(source="aoty", rank=2, artist="Artist One", album="Album One")]
        return {"aoty": aoty}

    with _s() as s:
        res = run_refresh(s, source_fetchers=fetchers(), mb=FlakyMB(), lidarr=None,
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        rows = s.exec(select(Suggestion)).all()
        assert len(rows) == 1 and rows[0].artist_mbid == "art-1"  # good album persisted
        assert res.suggestions_upserted == 1
        assert res.failed_resolves == 1  # bad album counted, not fatal


def test_refresh_uses_scraped_genres_when_mb_genres_error():
    """If artist_genres fails, fall back to scraped genres rather than dropping the artist."""
    import httpx

    class GenreBoomMB:
        def resolve(self, artist, album):
            return MBResolution(artist_mbid="art-1", artist_name="Artist One",
                                album_mbid="rg-1", confidence="high", mb_score=100)
        def artist_genres(self, mbid):
            raise httpx.HTTPStatusError("503", request=None, response=None)

    with _s() as s:
        run_refresh(s, source_fetchers=_fetchers(), mb=GenreBoomMB(), lidarr=None,
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(Suggestion)).one()
        assert row.artist_mbid == "art-1"
        assert set(row.genres) == {"Post-Punk"}  # scraped genre kept despite genres API failure


def test_refresh_never_resurrects_banned():
    with _s() as s:
        s.add(BannedArtist(artist_mbid="art-1", artist_name="Artist One")); s.commit()
        run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarr(),
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        assert s.exec(select(Suggestion)).first() is None


def test_refresh_preserves_removed_state():
    with _s() as s:
        original = Suggestion(artist_mbid="art-1", artist_name="Artist One",
                              album_name="Old", year=2020, sources=["manual"],
                              rank=42, score=1.0, confidence="fuzzy", genres=["Jazz"],
                              genre_match_score=0.5, compatible=False, state="removed")
        s.add(original); s.commit()
        before = s.exec(select(Suggestion)).one().model_dump()
        res = run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarr(),
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(Suggestion)).one()
        after = row.model_dump()
        assert before == after  # every field byte-for-byte untouched, not just state/album
        assert res.suggestions_upserted == 0  # a fully-skipped removed row isn't counted either


def test_failing_source_is_skipped():
    def boom(year): raise RuntimeError("down")
    with _s() as s:
        res = run_refresh(s, source_fetchers={"aoty": boom}, mb=FakeMB(), lidarr=None,
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        assert "aoty" in res.skipped_sources


def test_refresh_updates_existing_pending_preserving_state_and_created_at():
    with _s() as s:
        # Seed an existing pending suggestion
        old_dt = datetime(2000, 1, 1, tzinfo=timezone.utc)  # sqlmodel round-trips UTC-aware
        original = Suggestion(
            artist_mbid="art-1", artist_name="Artist One",
            album_name="OLD ALBUM", year=2024, rank=99, score=0.0,
            state="pending", sources=["manual"], confidence="high",
            genres=["Jazz"], genre_match_score=0.0, compatible=False
        )
        s.add(original)
        s.commit()
        # Override created_at and updated_at to a known old timestamp
        row = s.exec(select(Suggestion)).one()
        row.created_at = old_dt
        row.updated_at = old_dt
        s.add(row)
        s.commit()

        # Run refresh that returns different data
        res = run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarr(),
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})

        # Verify the row was updated and exactly one exists
        row = s.exec(select(Suggestion)).one()
        assert row.album_name == "Album One", f"Expected 'Album One', got {row.album_name}"
        assert row.rank == 1, f"Expected rank 1, got {row.rank}"
        assert row.year == 2025, f"Expected year 2025, got {row.year}"
        assert row.state == "pending", f"State should be preserved as pending, got {row.state}"
        assert row.created_at == old_dt, f"created_at should not change, expected {old_dt}, got {row.created_at}"
        assert row.updated_at > old_dt, f"updated_at should be bumped, expected > {old_dt}, got {row.updated_at}"
        assert res.suggestions_upserted == 1


def test_refresh_tags_lidarr_state_instead_of_skipping_owned_artist():
    # New behavior: owning the ARTIST no longer drops the album. The suggestion is
    # created and tagged by album-level Lidarr state so new releases stay visible.
    class FakeLidarrDownloaded:
        def get_library(self):
            return [LidarrArtist(foreign_artist_id="art-1", artist_name="Owned", genres=["Rock"])]

        def get_album_states(self):
            return {"rg-1": "downloaded"}   # rg-1 is FakeMB's album_mbid for Album One

    with _s() as s:
        res = run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarrDownloaded(),
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(Suggestion)).one()      # created, NOT skipped
        assert row.lidarr_state == "downloaded"
        assert res.suggestions_upserted == 1


def test_refresh_counts_newly_downloaded_since_last_refresh():
    # A suggestion previously "wanted" whose album Lidarr has now downloaded counts
    # as newly-in-library (a wanted -> downloaded transition on an existing row).
    class FakeLidarrDownloaded:
        def get_library(self):
            return []

        def get_album_states(self):
            return {"rg-1": "downloaded"}

    with _s() as s:
        s.add(Suggestion(artist_mbid="art-1", artist_name="Artist One", album_name="Album One",
                         year=2025, album_mbid="rg-1", lidarr_state="wanted", state="pending"))
        s.commit()
        res = run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarrDownloaded(),
                          years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        assert res.newly_downloaded == 1
        assert s.exec(select(Suggestion)).one().lidarr_state == "downloaded"


def test_refresh_auto_approves_new_owned_album():
    # anything Lidarr knows about (here "wanted") is created approved, not pending.
    class FakeLidarrOwned:
        def get_library(self):
            return []

        def get_album_states(self):
            return {"rg-1": "wanted"}

    with _s() as s:
        run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarrOwned(),
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(Suggestion)).one()
        assert row.state == "approved" and row.decided_at is not None


def test_refresh_promotes_existing_pending_when_owned_but_leaves_manual_states():
    class FakeLidarrOwned:
        def get_library(self):
            return []

        def get_album_states(self):
            return {"rg-1": "downloaded"}

    with _s() as s:
        s.add(Suggestion(artist_mbid="art-1", artist_name="Artist One", album_name="Album One",
                         year=2025, album_mbid="rg-1", lidarr_state="absent", state="pending"))
        s.commit()
        run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarrOwned(),
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        assert s.exec(select(Suggestion)).one().state == "approved"


def test_refresh_tags_absent_when_album_not_in_lidarr():
    with _s() as s:
        # FakeLidarr.get_album_states() returns {} -> nothing matches -> absent
        run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarr(),
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={})
        assert s.exec(select(Suggestion)).one().lidarr_state == "absent"


def test_auto_approve_sets_approved():
    with _s() as s:
        run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarr(),
                    years=[2025], sources=["aoty"], genre_prefs={}, macro_prefs={}, auto_approve=True)
        from tastearr.models import Suggestion
        from sqlmodel import select
        assert s.exec(select(Suggestion)).one().state == "approved"


def test_refresh_labels_year_from_source():
    def fetchers():
        def aoty(year):
            return [RawAlbum(source="aoty", rank=1, artist="Artist One",
                             album="Album One", score=91, genres=["Post-Punk"], year=2026)]
        return {"aoty": aoty}

    with _s() as s:
        run_refresh(s, source_fetchers=fetchers(), mb=FakeMB(), lidarr=FakeLidarr(),
                    years=[2025, 2026], sources=["aoty"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(Suggestion)).one()
        assert row.year == 2026, f"Expected year 2026, got {row.year}"


def test_refresh_merges_multiple_sources():
    def multi_fetchers():
        def aoty(year):
            return [RawAlbum(source="aoty", rank=1, artist="Artist One",
                           album="Album One", score=90, genres=["Rock"])]
        def pitchfork(year):
            return [RawAlbum(source="pitchfork", rank=5, artist="Artist One",
                           album="Album One", score=95, genres=["Indie"])]
        return {"aoty": aoty, "pitchfork": pitchfork}

    with _s() as s:
        res = run_refresh(s, source_fetchers=multi_fetchers(), mb=FakeMB(), lidarr=FakeLidarr(),
                          years=[2025], sources=["aoty", "pitchfork"], genre_prefs={}, macro_prefs={})

        # Verify exactly one merged row
        rows = s.exec(select(Suggestion)).all()
        assert len(rows) == 1, f"Expected 1 suggestion, got {len(rows)}"
        row = rows[0]
        assert row.rank == 1, f"Expected lowest rank=1, got {row.rank}"
        assert row.score == 95.0, f"Expected highest score=95.0, got {row.score}"
        assert set(row.sources) == {"aoty", "pitchfork"}, f"Expected sources union, got {set(row.sources)}"
        # genres should include union of both sources + artist_genres from FakeMB
        assert {"Rock", "Indie"} <= set(row.genres), f"Expected genres to include Rock and Indie, got {set(row.genres)}"


def test_refresh_persists_album_mbid_and_source_details():
    def fetchers():
        def aoty(year):
            return [RawAlbum(source="aoty", rank=1, artist="Artist One",
                             album="Album One", score=91, genres=["Rock"])]
        def pitchfork(year):
            return [RawAlbum(source="pitchfork", rank=7, artist="Artist One",
                             album="Album One", score=None, genres=["Indie"])]
        return {"aoty": aoty, "pitchfork": pitchfork}

    with _s() as s:
        run_refresh(s, source_fetchers=fetchers(), mb=FakeMB(), lidarr=None,
                    years=[2025], sources=["aoty", "pitchfork"], genre_prefs={}, macro_prefs={})
        row = s.exec(select(Suggestion)).one()
        assert row.album_mbid == "rg-1"  # from FakeMB resolution
        details = {d["source"]: d for d in row.source_details}
        assert details["aoty"]["rank"] == 1 and details["aoty"]["score"] == 91
        assert details["pitchfork"]["rank"] == 7 and details["pitchfork"]["score"] is None
        assert row.rank == 1 and row.score == 91  # best-of semantics unchanged


def test_run_refresh_love_boosts_and_block_excludes():
    # Love "post-punk": compatible, genre_match_score = weight(Rock=1) + LOVE_BONUS on post-punk
    with _s() as s:
        run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarr(),
                    years=[2025], sources=["aoty"], genre_prefs={"post-punk": "love"}, macro_prefs={})
        row = s.exec(select(Suggestion)).first()
        assert row.compatible is True
        assert row.genre_match_score >= LOVE_BONUS_DEFAULT   # boosted well above the plain weight
    # Block "rock": the owned genre is blocked -> incompatible
    with _s() as s:
        run_refresh(s, source_fetchers=_fetchers(), mb=FakeMB(), lidarr=FakeLidarr(),
                    years=[2025], sources=["aoty"], genre_prefs={"rock": "block"}, macro_prefs={})
        row = s.exec(select(Suggestion)).first()
        assert row.compatible is False
