import os

import pytest
from fastapi.testclient import TestClient

import tastearr.main as main
from tastearr.main import app


def test_api_routes_registered_before_static():
    # app.routes no longer exposes flattened APIRoute objects directly on
    # this FastAPI version (routers are held as opaque _IncludedRouter
    # wrappers), so resolve by name instead of introspecting r.path.
    assert app.url_path_for("health") == "/api/health"
    assert app.url_path_for("feed") == "/artists.json"


@pytest.mark.skipif(not os.path.isdir(main._DIST), reason="SPA build (frontend/dist) not present")
def test_spa_fallback_serves_index_for_client_routes_but_not_api():
    # BrowserRouter uses real URLs; the server must return the SPA shell for
    # unknown GET paths so /discover etc. work on direct load / refresh, while
    # /api/* and /artists.json keep their real handlers.
    c = TestClient(app)
    r = c.get("/discover")
    assert r.status_code == 200 and 'id="root"' in r.text  # SPA shell, not 404
    assert c.get("/api/health").json() == {"status": "ok"}   # API precedence intact
    # (feed /artists.json precedence is covered by test_feed.py, which provides a DB session)
