import json
import tastearr.runner as runner
from tastearr.models import AppSetting
from tastearr.pipeline import RefreshResult
from sqlmodel import SQLModel, Session, create_engine


def _session():
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    return Session(eng)


def test_save_and_load_floors_round_trip():
    with _session() as s:
        assert runner.load_floors(s) is None
        runner.save_floors(s, {"aoty": 2001, "pitchfork": 2003})
        assert runner.load_floors(s) == {"aoty": 2001, "pitchfork": 2003}
        # upsert overwrites
        runner.save_floors(s, {"aoty": 1999})
        assert runner.load_floors(s) == {"aoty": 1999}


def test_load_floors_returns_none_on_malformed_json():
    with _session() as s:
        s.add(AppSetting(key=runner.FLOORS_KEY, value="not json"))
        s.commit()
        assert runner.load_floors(s) is None


def test_discover_job_probes_and_persists(monkeypatch):
    monkeypatch.setattr(runner, "get_config", lambda s: {
        "sources": "aoty,pitchfork", "genre_excludes": "", "flaresolverr_url": "x",
        "lidarr_url": "", "lidarr_api_key": "", "auto_approve": "false"})
    monkeypatch.setattr(runner, "build_source_fetchers",
                        lambda cfg, client: {"aoty": lambda y: [], "pitchfork": lambda y: []})
    monkeypatch.setattr(runner, "current_year", lambda: 2026)
    monkeypatch.setattr(runner, "discover_source_years",
                        lambda fetchers, sources, start, **k: {"aoty": [2026, 2025, 2024], "pitchfork": [2026, 2025]})
    saved = {}
    monkeypatch.setattr(runner, "save_floors", lambda s, floors: saved.update(floors))

    runner.discover_job()

    assert saved == {"aoty": 2024, "pitchfork": 2025}   # floor = earliest (last in descending list)
    assert runner.BACKFILL["status"] == "done"
    assert runner.BACKFILL["running"] is False


def test_backfill_year_job_runs_single_year_and_aggregates(monkeypatch):
    monkeypatch.setattr(runner, "get_config", lambda s: {
        "sources": "aoty", "genre_excludes": "", "flaresolverr_url": "x",
        "lidarr_url": "", "lidarr_api_key": "", "auto_approve": "false"})
    monkeypatch.setattr(runner, "load_genre_prefs", lambda s: {})
    monkeypatch.setattr(runner, "load_macro_prefs", lambda s: {})
    monkeypatch.setattr(runner, "build_source_fetchers", lambda cfg, client: {"aoty": lambda y: []})
    monkeypatch.setattr(runner, "MusicBrainzClient", lambda *a, **k: object())
    seen = {}

    def fake_run(session, **kw):
        seen["years"] = kw["years"]
        seen["sources"] = kw["sources"]
        return RefreshResult(scraped=5, resolved=3, suggestions_upserted=3)

    monkeypatch.setattr(runner, "run_refresh", fake_run)

    runner.backfill_year_job(2015)

    assert seen["years"] == [2015]
    assert seen["sources"] == ["aoty"]
    assert runner.BACKFILL["status"] == "done"
    assert runner.BACKFILL["current_year"] == 2015
    assert runner.BACKFILL["years_done"] == 1
    assert runner.BACKFILL["result"]["suggestions_upserted"] == 3
    assert runner.BACKFILL["running"] is False


def test_discover_job_skips_when_refresh_running(monkeypatch):
    called = {"ran": False}
    monkeypatch.setattr(runner, "get_config", lambda s: called.__setitem__("ran", True) or {})
    runner.STATUS["running"] = True
    try:
        runner.discover_job()
        assert called["ran"] is False
    finally:
        runner.STATUS["running"] = False


def test_backfill_year_job_skips_when_refresh_running(monkeypatch):
    called = {"ran": False}
    monkeypatch.setattr(runner, "get_config", lambda s: called.__setitem__("ran", True) or {})
    runner.STATUS["running"] = True
    try:
        runner.backfill_year_job(2015)
        assert called["ran"] is False
    finally:
        runner.STATUS["running"] = False


def test_skipping_job_clears_the_backfill_lock_it_was_handed():
    # The endpoint sets BACKFILL["running"]=True before spawning the thread. If the
    # job then aborts because a refresh is running, it must clear the flag — otherwise
    # the lock stays stuck True until process restart, blocking every future job.
    runner.STATUS["running"] = True
    try:
        for job in (runner.discover_job, lambda: runner.backfill_year_job(2015)):
            runner.BACKFILL["running"] = True
            job()
            assert runner.BACKFILL["running"] is False
    finally:
        runner.STATUS["running"] = False
        runner.BACKFILL["running"] = False
