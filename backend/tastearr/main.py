import contextlib
import logging
import os

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from tastearr.auth import weak_password_reason
from tastearr.db import init_db
from tastearr.config import get_settings
from tastearr import scheduler
from tastearr.settings_service import get_config
from tastearr import activity, warm
from tastearr.routers import health, suggestions, feed, refresh, profile_api, settings_api, cover, activity_api, missing


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    weak = weak_password_reason(get_settings().app_password)
    if weak:
        logging.getLogger("tastearr").warning("%s", weak)
    init_db()
    activity.install()
    warm.start()
    under_pytest = os.environ.get("PYTEST_CURRENT_TEST") is not None
    if not under_pytest:
        # Resume warming the backlog after a restart (the queue is in-memory), so
        # detail keeps filling in — and its progress shows on the Activity page —
        # without waiting for the next refresh.
        from sqlmodel import Session
        from tastearr.db import engine
        with contextlib.suppress(Exception), Session(engine) as s:
            warm.enqueue_unwarmed(s)

        import threading

        def _deezer_backfill():
            from tastearr.db import engine as _eng
            with contextlib.suppress(Exception), Session(_eng) as s:
                warm.backfill_deezer_ids(s)

        threading.Thread(target=_deezer_backfill, daemon=True).start()

        # Settings-page value (DB) wins over the env default, like every other key.
        with Session(engine) as s:
            cron = get_config(s)["refresh_cron"]
        err = scheduler.cron_error(cron)
        if err:
            logging.getLogger("tastearr").error("ignoring invalid refresh_cron %r: %s", cron, err)
            cron = ""
        scheduler.start(cron)
    yield
    scheduler.shutdown()


app = FastAPI(title="Tastearr", lifespan=lifespan)


app.include_router(health.router)
app.include_router(feed.router)
app.include_router(cover.router)  # unauthenticated: served to <img> tags
app.include_router(suggestions.router)
app.include_router(refresh.router)
app.include_router(profile_api.router)
app.include_router(settings_api.router)
app.include_router(activity_api.router)
app.include_router(missing.router)

_DIST = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"))
if os.path.isdir(_DIST):
    _ASSETS = os.path.join(_DIST, "assets")
    if os.path.isdir(_ASSETS):
        app.mount("/assets", StaticFiles(directory=_ASSETS), name="assets")
    _INDEX = os.path.join(_DIST, "index.html")

    @app.get("/{full_path:path}")
    async def spa_fallback(full_path: str):
        # The API routers and /artists.json are registered above and take
        # precedence. Every other GET returns a real static file if one exists
        # (favicon, etc.), else the SPA shell — so client-side routes such as
        # /discover resolve on direct load and refresh (BrowserRouter).
        candidate = os.path.normpath(os.path.join(_DIST, full_path))
        if full_path and candidate.startswith(_DIST + os.sep) and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(_INDEX)
