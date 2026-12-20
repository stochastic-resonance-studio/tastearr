import tastearr.runner as runner
from tastearr.pipeline import RefreshResult


def test_backfill_job_aggregates_counters_and_transitions(monkeypatch):
    monkeypatch.setattr(runner, "get_config", lambda s: {
        "sources": "aoty", "genre_excludes": "", "flaresolverr_url": "x",
        "lidarr_url": "", "lidarr_api_key": "", "auto_approve": "false"})
    monkeypatch.setattr(runner, "load_genre_prefs", lambda s: {})
    monkeypatch.setattr(runner, "load_macro_prefs", lambda s: {})
    monkeypatch.setattr(runner, "build_source_fetchers", lambda cfg, client: {"aoty": lambda y: []})
    monkeypatch.setattr(runner, "current_year", lambda: 2026)
    monkeypatch.setattr(runner, "discover_source_years",
                        lambda fetchers, sources, start, **k: {"aoty": [2026, 2025, 2024]})
    monkeypatch.setattr(runner, "MusicBrainzClient", lambda *a, **k: object())

    seen_years = []

    def fake_run(session, **kw):
        seen_years.append(kw["years"])
        assert kw["sources"] == ["aoty"]
        return RefreshResult(scraped=2, resolved=1, suggestions_upserted=1)

    monkeypatch.setattr(runner, "run_refresh", fake_run)

    runner.backfill_job()

    assert seen_years == [[2026], [2025], [2024]]           # newest-first, one year per call
    assert runner.BACKFILL["status"] == "done"
    assert runner.BACKFILL["running"] is False
    assert runner.BACKFILL["years_total"] == 3
    assert runner.BACKFILL["years_done"] == 3
    assert runner.BACKFILL["result"]["suggestions_upserted"] == 3
    assert runner.BACKFILL["result"]["scraped"] == 6


def test_backfill_job_only_passes_sources_that_cover_the_year(monkeypatch):
    monkeypatch.setattr(runner, "get_config", lambda s: {
        "sources": "aoty,pitchfork", "genre_excludes": "", "flaresolverr_url": "x",
        "lidarr_url": "", "lidarr_api_key": "", "auto_approve": "false"})
    monkeypatch.setattr(runner, "load_genre_prefs", lambda s: {})
    monkeypatch.setattr(runner, "load_macro_prefs", lambda s: {})
    monkeypatch.setattr(runner, "build_source_fetchers",
                        lambda cfg, client: {"aoty": lambda y: [], "pitchfork": lambda y: []})
    monkeypatch.setattr(runner, "current_year", lambda: 2026)
    # aoty goes back to 2024; pitchfork only 2026
    monkeypatch.setattr(runner, "discover_source_years",
                        lambda fetchers, sources, start, **k: {"aoty": [2026, 2025, 2024], "pitchfork": [2026]})
    monkeypatch.setattr(runner, "MusicBrainzClient", lambda *a, **k: object())

    by_year = {}

    def fake_run(session, **kw):
        (year,) = kw["years"]
        by_year[year] = list(kw["sources"])
        return RefreshResult()

    monkeypatch.setattr(runner, "run_refresh", fake_run)

    runner.backfill_job()

    assert by_year[2026] == ["aoty", "pitchfork"]
    assert by_year[2025] == ["aoty"]
    assert by_year[2024] == ["aoty"]


def test_backfill_job_records_error_and_clears_running(monkeypatch):
    monkeypatch.setattr(runner, "get_config", lambda s: (_ for _ in ()).throw(RuntimeError("boom")))
    runner.backfill_job()
    assert runner.BACKFILL["status"] == "failed"
    assert "boom" in runner.BACKFILL["error"]
    assert runner.BACKFILL["running"] is False


def test_refresh_job_queues_album_detail_after_discovery(monkeypatch):
    # After a successful refresh, newly-resolved rows must be queued for detail
    # (release date / tracklist) so it loads during discovery, not only on view.
    import tastearr.runner as runner
    from tastearr import warm
    monkeypatch.setattr(runner, "run_pipeline",
                        lambda s, progress=None: RefreshResult(scraped=1, resolved=1, suggestions_upserted=1))
    called = {"n": 0}
    monkeypatch.setattr(warm, "enqueue_unwarmed",
                        lambda session: called.__setitem__("n", called["n"] + 1))
    runner.BACKFILL["running"] = False
    runner.refresh_job()
    assert called["n"] == 1
    assert runner.STATUS["last_error"] is None


def test_refresh_job_completes_even_if_detail_queueing_fails(monkeypatch):
    # Detail queueing is best-effort: a snag there must not fail a done refresh.
    import tastearr.runner as runner
    from tastearr import warm
    monkeypatch.setattr(runner, "run_pipeline",
                        lambda s, progress=None: RefreshResult(suggestions_upserted=1))
    def boom(session):
        raise RuntimeError("queue down")
    monkeypatch.setattr(warm, "enqueue_unwarmed", boom)
    runner.BACKFILL["running"] = False
    runner.refresh_job()
    assert runner.STATUS["last_error"] is None
    assert runner.STATUS["running"] is False


def test_refresh_job_skips_when_backfill_running(monkeypatch):
    # A flag (not a raise): refresh_job's try/except would swallow an exception,
    # so raising couldn't distinguish "guarded" from "ran then errored". The flag
    # proves run_pipeline is never entered while a backfill holds the lock.
    import tastearr.runner as runner
    called = {"ran": False}
    monkeypatch.setattr(runner, "run_pipeline", lambda s, progress=None: called.__setitem__("ran", True))
    runner.BACKFILL["running"] = True
    try:
        runner.refresh_job()  # must early-return before touching STATUS
        assert called["ran"] is False
        assert runner.STATUS["running"] is False
    finally:
        runner.BACKFILL["running"] = False


def test_backfill_job_skips_when_refresh_running(monkeypatch):
    import tastearr.runner as runner
    def boom(session):
        raise AssertionError("backfill must not run while a refresh is in progress")
    monkeypatch.setattr(runner, "get_config", boom)
    prev_status = dict(runner.BACKFILL)
    runner.STATUS["running"] = True
    try:
        runner.backfill_job()  # must early-return, not raise
        # backfill did not start: status not moved to probing/running
        assert runner.BACKFILL["status"] == prev_status["status"]
    finally:
        runner.STATUS["running"] = False
