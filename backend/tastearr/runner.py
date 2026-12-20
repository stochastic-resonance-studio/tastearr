import json
import logging

import httpx
from sqlmodel import Session

from tastearr.db import engine
from tastearr.settings_service import get_config, parse_list, year_range
from tastearr.clients.musicbrainz import MusicBrainzClient
from tastearr.clients.album_enrich import find_existing_mb


def _make_existence_check(mb, client, token):
    """A (artist, album) -> mbid|None probe for run_refresh: the Discogs-locator +
    MB /ws/2/url existence check, so refreshes catch records that text search misses."""
    def check(artist: str, album: str):
        m = find_existing_mb(mb, artist, album, client=client, token=token or None)
        return m.mbid if m else None
    return check
from tastearr.clients.lidarr import LidarrClient
from tastearr.config import get_settings
from tastearr.models import AppSetting
from tastearr.profile import load_genre_prefs, load_macro_prefs, love_bonus_from_config
from tastearr.sources.aoty import fetch_aoty
from tastearr.sources.listsource import fetch_list_source
from tastearr.sources.registry import LIST_SOURCES
from tastearr.pipeline import run_refresh, RefreshResult
from tastearr.backfill import current_year, discover_source_years
from tastearr import warm

_log = logging.getLogger("tastearr.runner")

STATUS = {"running": False, "last_result": None, "last_error": None, "progress": None}


def _queue_detail(session: Session) -> None:
    """Queue album detail (release date, tracklist) for every resolved suggestion
    that has none yet. Best-effort: a completed discovery run must never be marked
    failed just because follow-up detail queueing hit a snag."""
    try:
        warm.enqueue_unwarmed(session)
    except Exception as e:  # noqa: BLE001 — detail queueing must not break refresh
        _log.warning("enqueue_unwarmed failed: %s", e)


def _parse_bool(value: str) -> bool:
    return str(value).strip().lower() in ("true", "1", "yes")


def build_source_fetchers(cfg: dict, client: httpx.Client) -> dict:
    """Map source name -> (year) -> list[RawAlbum].

    `aoty` is always wired. `metacritic` and `pitchfork` (Tasks 18-19) are
    optional: their modules don't exist yet, so the imports are attempted
    lazily here and guarded with try/except ImportError. If a module is
    absent, its key is simply omitted from the returned dict — run_refresh
    already skips any configured source name that has no fetcher.
    """
    fs = cfg["flaresolverr_url"]
    fetchers: dict = {
        "aoty": lambda year: fetch_aoty(year, fs, client),
    }
    try:
        from tastearr.sources.metacritic import fetch_metacritic
        fetchers["metacritic"] = lambda year: fetch_metacritic(year, client)
    except ImportError:
        pass
    try:
        from tastearr.sources.pitchfork import fetch_pitchfork
        fetchers["pitchfork"] = lambda year: fetch_pitchfork(year, client)
    except ImportError:
        pass
    for spec in LIST_SOURCES:
        # default arg binds spec per-iteration (avoids late-binding closure bug)
        fetchers[spec.name] = (
            lambda year, spec=spec: fetch_list_source(year, spec, client, fs)
        )
    try:
        from tastearr.sources.bandcamp import fetch_bandcamp
        fetchers["bandcamp"] = lambda year: fetch_bandcamp(year, client)
    except ImportError:
        pass
    return fetchers


def run_pipeline(session: Session, progress: dict | None = None) -> RefreshResult:
    cfg = get_config(session)
    years = year_range(cfg)
    sources = parse_list(cfg["sources"])
    prefs = load_genre_prefs(session)
    macro_prefs = load_macro_prefs(session)
    love_bonus = love_bonus_from_config(cfg)
    contact = get_settings().musicbrainz_contact
    with httpx.Client() as client:
        mb = MusicBrainzClient(client, session, contact)
        lidarr = None
        if cfg.get("lidarr_url") and cfg.get("lidarr_api_key"):
            lidarr = LidarrClient(cfg["lidarr_url"], cfg["lidarr_api_key"], client)
        fetchers = build_source_fetchers(cfg, client)
        auto_approve = _parse_bool(cfg.get("auto_approve", "false"))
        return run_refresh(session, source_fetchers=fetchers, mb=mb, lidarr=lidarr,
                           years=years, sources=sources, genre_prefs=prefs, macro_prefs=macro_prefs,
                           love_bonus=love_bonus,
                           auto_approve=auto_approve, progress=progress,
                           existence_check=_make_existence_check(mb, client, cfg.get("discogs_token")))


def refresh_job() -> None:
    if BACKFILL["running"]:
        _log.warning("refresh_job skipped: backfill in progress")
        return
    STATUS["running"] = True
    STATUS["last_error"] = None
    STATUS["progress"] = {"phase": "starting"}
    try:
        with Session(engine) as s:
            STATUS["last_result"] = run_pipeline(s, progress=STATUS["progress"]).model_dump()
            # Discovery resolved new album_mbids; queue their detail (release date,
            # tracklist) so it's ready without waiting for a user to open each row.
            _queue_detail(s)
    except Exception as e:  # noqa: BLE001 — surface any failure via STATUS
        STATUS["last_error"] = str(e)
    finally:
        STATUS["running"] = False


BACKFILL = {"running": False, "status": "idle", "current_year": None,
            "years_total": 0, "years_done": 0, "result": None, "error": None}


def _agg_result(totals: dict, r: RefreshResult) -> None:
    totals["scraped"] += r.scraped
    totals["resolved"] += r.resolved
    totals["suggestions_upserted"] += r.suggestions_upserted
    totals["failed_resolves"] += r.failed_resolves
    for s in r.skipped_sources:
        if s not in totals["skipped_sources"]:
            totals["skipped_sources"].append(s)


def backfill_job() -> None:
    """Full historical discovery: probe each source's floor, then run the normal
    pipeline once per discovered year (newest-first), passing only the sources
    that cover that year. Reuses MBCache + idempotent upsert, so re-triggering a
    partial run resumes cheaply."""
    if STATUS["running"]:
        _log.warning("backfill_job skipped: refresh in progress")
        # The endpoint set BACKFILL["running"]=True before spawning us; clear it
        # so an aborted start never leaves the lock stuck until process restart.
        BACKFILL["running"] = False
        return
    BACKFILL.update(running=True, status="probing", current_year=None,
                    years_total=0, years_done=0, result=None, error=None)
    totals = {"scraped": 0, "resolved": 0, "suggestions_upserted": 0,
              "failed_resolves": 0, "skipped_sources": []}
    try:
        with Session(engine) as session:
            cfg = get_config(session)
            sources = parse_list(cfg["sources"])
            prefs = load_genre_prefs(session)
            macro_prefs = load_macro_prefs(session)
            love_bonus = love_bonus_from_config(cfg)
            contact = get_settings().musicbrainz_contact
            auto_approve = _parse_bool(cfg.get("auto_approve", "false"))
            start = current_year()
            with httpx.Client() as client:
                mb = MusicBrainzClient(client, session, contact)
                lidarr = None
                if cfg.get("lidarr_url") and cfg.get("lidarr_api_key"):
                    lidarr = LidarrClient(cfg["lidarr_url"], cfg["lidarr_api_key"], client)
                fetchers = build_source_fetchers(cfg, client)
                source_years = discover_source_years(fetchers, sources, start)
                all_years = sorted({y for ys in source_years.values() for y in ys}, reverse=True)
                BACKFILL.update(status="running", years_total=len(all_years))
                _log.info("backfill all start: %d years", len(all_years))
                for y in all_years:
                    BACKFILL["current_year"] = y
                    covering = [s for s in sources if y in source_years.get(s, [])]
                    r = run_refresh(session, source_fetchers=fetchers, mb=mb, lidarr=lidarr,
                                    years=[y], sources=covering, genre_prefs=prefs, macro_prefs=macro_prefs,
                                    love_bonus=love_bonus,
                                    auto_approve=auto_approve,
                                    existence_check=_make_existence_check(mb, client, cfg.get("discogs_token")))
                    _agg_result(totals, r)
                    BACKFILL["years_done"] += 1
            _queue_detail(session)  # queue detail for everything discovered
        _log.info("backfill all done: upserted=%d", totals["suggestions_upserted"])
        BACKFILL.update(status="done", result=totals)
    except Exception as e:  # noqa: BLE001 — surface any failure via BACKFILL
        BACKFILL.update(status="failed", error=str(e))
    finally:
        BACKFILL["running"] = False


FLOORS_KEY = "backfill_floors"


def load_floors(session: Session) -> dict[str, int] | None:
    """Read the persisted per-source floor map, or None if unset/corrupt."""
    row = session.get(AppSetting, FLOORS_KEY)
    if not row:
        return None
    try:
        data = json.loads(row.value)
        return {str(k): int(v) for k, v in data.items()}
    except (ValueError, TypeError, AttributeError):
        return None


def save_floors(session: Session, floors: dict[str, int]) -> None:
    row = session.get(AppSetting, FLOORS_KEY)
    payload = json.dumps(floors)
    if row:
        row.value = payload
    else:
        row = AppSetting(key=FLOORS_KEY, value=payload)
    session.add(row)
    session.commit()


def discover_job() -> None:
    """Probe each configured source's earliest year with data and persist the
    floor map. Mutually exclusive with a running weekly refresh."""
    if STATUS["running"]:
        _log.warning("discover_job skipped: refresh in progress")
        BACKFILL["running"] = False
        return
    BACKFILL.update(running=True, status="probing", current_year=None,
                    years_total=0, years_done=0, result=None, error=None)
    _log.info("discover start")
    try:
        with Session(engine) as session:
            cfg = get_config(session)
            sources = parse_list(cfg["sources"])
            start = current_year()
            with httpx.Client() as client:
                fetchers = build_source_fetchers(cfg, client)
                source_years = discover_source_years(fetchers, sources, start)
            floors = {name: (ys[-1] if ys else start) for name, ys in source_years.items()}
            save_floors(session, floors)
            _log.info("discover done: floors=%s", floors)
        BACKFILL.update(status="done", result={"floors": floors})
    except Exception as e:  # noqa: BLE001 — surface via BACKFILL
        BACKFILL.update(status="failed", error=str(e))
    finally:
        BACKFILL["running"] = False


def backfill_year_job(year: int) -> None:
    """Run the normal pipeline for a single year across configured sources.
    Mutually exclusive with a running weekly refresh."""
    if STATUS["running"]:
        _log.warning("backfill_year_job skipped: refresh in progress")
        BACKFILL["running"] = False
        return
    BACKFILL.update(running=True, status="running", current_year=year,
                    years_total=1, years_done=0, result=None, error=None)
    _log.info("backfill year %d start", year)
    totals = {"scraped": 0, "resolved": 0, "suggestions_upserted": 0,
              "failed_resolves": 0, "skipped_sources": []}
    try:
        with Session(engine) as session:
            cfg = get_config(session)
            sources = parse_list(cfg["sources"])
            prefs = load_genre_prefs(session)
            macro_prefs = load_macro_prefs(session)
            love_bonus = love_bonus_from_config(cfg)
            contact = get_settings().musicbrainz_contact
            auto_approve = _parse_bool(cfg.get("auto_approve", "false"))
            with httpx.Client() as client:
                mb = MusicBrainzClient(client, session, contact)
                lidarr = None
                if cfg.get("lidarr_url") and cfg.get("lidarr_api_key"):
                    lidarr = LidarrClient(cfg["lidarr_url"], cfg["lidarr_api_key"], client)
                fetchers = build_source_fetchers(cfg, client)
                r = run_refresh(session, source_fetchers=fetchers, mb=mb, lidarr=lidarr,
                                years=[year], sources=sources, genre_prefs=prefs, macro_prefs=macro_prefs,
                                love_bonus=love_bonus,
                                auto_approve=auto_approve,
                                existence_check=_make_existence_check(mb, client, cfg.get("discogs_token")))
                _agg_result(totals, r)
            BACKFILL["years_done"] = 1
            _queue_detail(session)  # queue detail for this year's discoveries
            _log.info("backfill year %d done: upserted=%d", year, totals["suggestions_upserted"])
        BACKFILL.update(status="done", result=totals)
    except Exception as e:  # noqa: BLE001 — surface via BACKFILL
        BACKFILL.update(status="failed", error=str(e))
    finally:
        BACKFILL["running"] = False
