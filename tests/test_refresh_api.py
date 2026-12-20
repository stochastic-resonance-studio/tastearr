import time
import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool
from tastearr.main import app
from tastearr.db import get_session
import tastearr.runner as refresh_mod
from tastearr.pipeline import RefreshResult


@pytest.fixture
def client(monkeypatch):
    def fake_run(session, progress=None):
        return RefreshResult(scraped=3, resolved=2, suggestions_upserted=2)
    monkeypatch.setattr(refresh_mod, "run_pipeline", fake_run)

    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(eng)

    def _override():
        with Session(eng) as s:
            yield s
    app.dependency_overrides[get_session] = _override
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_refresh_runs_and_status_reports(client):
    assert client.post("/api/refresh").json()["started"] is True
    # poll until refresh completes (background thread is fire-and-forget)
    st = None
    for _ in range(50):
        st = client.get("/api/refresh/status").json()
        if not st["running"]:
            break
        time.sleep(0.02)
    assert st["last_result"]["suggestions_upserted"] == 2
    assert st["running"] is False


def test_refresh_already_running_returns_started_false(client):
    refresh_mod.STATUS["running"] = True
    try:
        resp = client.post("/api/refresh").json()
        assert resp["started"] is False
    finally:
        refresh_mod.STATUS["running"] = False


def test_profile_without_lidarr_returns_empty(client):
    resp = client.get("/api/profile").json()
    assert resp["top_genres"] == [] and resp["total_artists"] == 0


def test_backfill_blocked_when_refresh_running(client):
    refresh_mod.STATUS["running"] = True
    try:
        assert client.post("/api/refresh/backfill").json()["started"] is False
    finally:
        refresh_mod.STATUS["running"] = False


def test_refresh_blocked_when_backfill_running(client):
    refresh_mod.BACKFILL["running"] = True
    try:
        assert client.post("/api/refresh").json()["started"] is False
    finally:
        refresh_mod.BACKFILL["running"] = False


def test_backfill_starts_and_status_reports(client, monkeypatch):
    monkeypatch.setattr(
        refresh_mod, "backfill_job",
        lambda: refresh_mod.BACKFILL.update(running=False, status="done"))
    assert client.post("/api/refresh/backfill").json()["started"] is True
    body = client.get("/api/refresh/backfill/status").json()
    assert "status" in body and "years_total" in body and "years_done" in body


def test_discover_blocked_when_busy(client):
    refresh_mod.STATUS["running"] = True
    try:
        assert client.post("/api/refresh/backfill/discover").json()["started"] is False
    finally:
        refresh_mod.STATUS["running"] = False


def test_backfill_year_blocked_when_busy(client):
    refresh_mod.BACKFILL["running"] = True
    try:
        assert client.post("/api/refresh/backfill/year/2015").json()["started"] is False
    finally:
        refresh_mod.BACKFILL["running"] = False


def test_discover_and_year_start(client, monkeypatch):
    monkeypatch.setattr(refresh_mod, "discover_job",
                        lambda: refresh_mod.BACKFILL.update(running=False, status="done"))
    monkeypatch.setattr(refresh_mod, "backfill_year_job",
                        lambda year: refresh_mod.BACKFILL.update(running=False, status="done"))
    assert client.post("/api/refresh/backfill/discover").json()["started"] is True
    # /discover sets BACKFILL["running"]=True and spawns a daemon thread to clear
    # it; the next start would race that thread. Clear it deterministically so the
    # second endpoint is exercised against a not-busy state, not thread timing.
    refresh_mod.BACKFILL["running"] = False
    assert client.post("/api/refresh/backfill/year/2015").json()["started"] is True


def test_overview_reports_floors_years_and_counts(client, monkeypatch):
    from tastearr.models import Suggestion
    from tastearr.db import get_session
    # seed floors + a couple suggestions via the overridden session
    gen = client.app.dependency_overrides[get_session]()
    session = next(gen)
    refresh_mod.save_floors(session, {"aoty": 2024})
    for i, y in enumerate([2026, 2026, 2025]):
        session.add(Suggestion(artist_mbid=f"m{i}", artist_name="X", album_name="Y",
                               year=y, sources=["aoty"], rank=1, score=0.0, confidence="high",
                               genres=[], genre_match_score=0.0, compatible=True, state="pending"))
    session.commit()
    # Patch the binding the /overview endpoint actually reads: refresh.py does
    # `from tastearr.backfill import current_year`, so it holds its own name —
    # patching tastearr.runner's copy would be a no-op (and leave the test
    # tied to the wall-clock year, failing on 2027-01-01).
    import tastearr.routers.refresh as refresh_router
    monkeypatch.setattr(refresh_router, "current_year", lambda: 2026)

    body = client.get("/api/refresh/backfill/overview").json()
    assert body["discovered"] is True
    assert body["floors"] == {"aoty": 2024}
    # years descending 2026..2024, with counts
    assert [y["year"] for y in body["years"]] == [2026, 2025, 2024]
    counts = {y["year"]: y["count"] for y in body["years"]}
    assert counts == {2026: 2, 2025: 1, 2024: 0}
    assert "job" in body and "running" in body["job"]
