import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool

from tastearr.main import app
from tastearr.db import get_session
from tastearr.models import Suggestion, GenrePreference, AppSetting
import tastearr.routers.profile_api as papi


@pytest.fixture
def ctx():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(eng)
    def _override():
        with Session(eng) as s:
            yield s
    app.dependency_overrides[get_session] = _override
    yield eng
    app.dependency_overrides.clear()


def test_put_genre_pref_upsert_and_neutral_delete(ctx):
    c = TestClient(app)
    assert c.put("/api/genre-prefs", json={"genre": "Electronic", "tier": "love"}).json()["tier"] == "love"
    with Session(ctx) as s:
        assert s.get(GenrePreference, "electronic").tier == "love"
    assert c.put("/api/genre-prefs", json={"genre": "Electronic", "tier": "neutral"}).json()["tier"] == "neutral"
    with Session(ctx) as s:
        assert s.get(GenrePreference, "electronic") is None


def test_put_genre_pref_invalid_tier_422(ctx):
    assert TestClient(app).put("/api/genre-prefs", json={"genre": "x", "tier": "nope"}).status_code == 422


def test_profile_empty_when_lidarr_unconfigured(ctx):
    body = TestClient(app).get("/api/profile").json()
    assert body["total_artists"] == 0 and body["top_genres"] == []


def test_rerank_updates_pending_suggestions(ctx, monkeypatch):
    # library: one artist with genre Techno -> weight 1; love Techno
    from tastearr.clients.lidarr import LidarrArtist
    monkeypatch.setattr(papi, "_library", lambda cfg: [LidarrArtist(
        foreign_artist_id="a", artist_name="A", genres=["Techno"], album_count=1)])
    with Session(ctx) as s:
        s.add(Suggestion(artist_mbid="m", artist_name="A", album_name="B", year=2025,
                         sources=["aoty"], genres=["Techno"], state="pending", album_mbid="rg"))
        s.add(GenrePreference(genre="techno", tier="love"))
        # pretend lidarr configured
        s.add(AppSetting(key="lidarr_url", value="http://x")); s.add(AppSetting(key="lidarr_api_key", value="k"))
        s.commit()
    r = TestClient(app).post("/api/profile/rerank").json()
    assert r["rescored"] == 1
    with Session(ctx) as s:
        row = s.exec(__import__("sqlmodel").select(Suggestion)).first()
        assert row.compatible is True and row.genre_match_score >= 26  # weight 1 + love bonus 25


def test_put_macro_pref_upsert_and_neutral_delete(ctx):
    from tastearr.models import GenrePreference
    c = TestClient(app)
    assert c.put("/api/macro-prefs", json={"macro": "Hip Hop", "tier": "block"}).json()["tier"] == "block"
    with Session(ctx) as s:
        assert s.get(GenrePreference, "macro:hip hop").tier == "block"
    assert c.put("/api/macro-prefs", json={"macro": "Hip Hop", "tier": "neutral"}).json()["tier"] == "neutral"
    with Session(ctx) as s:
        assert s.get(GenrePreference, "macro:hip hop") is None


def test_put_macro_pref_invalid_tier_422(ctx):
    assert TestClient(app).put("/api/macro-prefs", json={"macro": "x", "tier": "nope"}).status_code == 422


def test_profile_caches_lidarr_library_per_config(ctx, monkeypatch):
    from tastearr.clients.lidarr import LidarrArtist
    calls = {"n": 0, "fail": True}

    def lib(cfg):
        calls["n"] += 1
        if calls["fail"]:
            raise httpx.ConnectError("down")
        return [LidarrArtist(foreign_artist_id="a", artist_name="A", genres=["Techno"], album_count=1)]

    monkeypatch.setattr(papi, "_library", lib)
    monkeypatch.setattr(papi, "_album_years", lambda cfg: [2020])
    monkeypatch.setitem(papi._LIBRARY_CACHE, "key", None)
    with Session(ctx) as s:
        s.add(AppSetting(key="lidarr_url", value="http://x")); s.add(AppSetting(key="lidarr_api_key", value="k"))
        s.commit()
    c = TestClient(app)
    assert c.get("/api/profile").json()["total_artists"] == 0   # Lidarr down: not cached
    calls["fail"] = False
    assert c.get("/api/profile").json()["total_artists"] == 1
    assert c.get("/api/profile").json()["total_artists"] == 1
    assert calls["n"] == 2                                       # second success served from cache
    with Session(ctx) as s:
        s.get(AppSetting, "lidarr_api_key").value = "k2"
        s.commit()
    c.get("/api/profile")
    assert calls["n"] == 3                                       # config change refetches
