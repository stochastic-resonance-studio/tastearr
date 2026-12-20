from fastapi.testclient import TestClient
import tastearr.routers.activity_api as mod
from tastearr.main import app


class _Resp:
    def __init__(self, code):
        self.status_code = code


class _FakeClient:
    behavior = {}  # url-substring -> ("resp", code) | ("raise", None)

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, url):
        for sub, (kind, code) in _FakeClient.behavior.items():
            if sub in url:
                if kind == "raise":
                    raise RuntimeError("down")
                return _Resp(code)
        raise RuntimeError("unexpected url")


def _setup(monkeypatch):
    monkeypatch.setattr(mod.httpx, "Client", _FakeClient)
    monkeypatch.setattr(mod, "get_config",
                        lambda s: {"flaresolverr_url": "http://fs:8191", "lidarr_url": "http://lidarr:8686"})
    mod._UPSTREAM_CACHE.update(ts=0.0, data=None)


def test_upstreams_reports_each(monkeypatch):
    _setup(monkeypatch)
    _FakeClient.behavior = {"musicbrainz": ("resp", 200), "8686": ("resp", 500), "8191": ("raise", None)}
    body = TestClient(app).get("/api/health/upstreams").json()
    u = body["upstreams"]
    assert u["musicbrainz"]["ok"] is True and u["musicbrainz"]["detail"] == "HTTP 200"
    assert u["lidarr"]["ok"] is False and u["lidarr"]["detail"] == "HTTP 500"
    assert u["flaresolverr"]["ok"] is False and u["flaresolverr"]["detail"] == "RuntimeError"
    assert "checked_at" in body


def test_upstreams_caches_until_force(monkeypatch):
    _setup(monkeypatch)
    _FakeClient.behavior = {"musicbrainz": ("resp", 200), "8686": ("resp", 200), "8191": ("resp", 200)}
    c = TestClient(app)
    first = c.get("/api/health/upstreams").json()
    # flip everything to failing; without force the cached (all-ok) result is returned
    _FakeClient.behavior = {"musicbrainz": ("raise", None), "8686": ("raise", None), "8191": ("raise", None)}
    cached = c.get("/api/health/upstreams").json()
    assert cached == first
    forced = c.get("/api/health/upstreams?force=1").json()
    assert forced["upstreams"]["musicbrainz"]["ok"] is False


def test_upstreams_reports_not_configured_when_url_missing(monkeypatch):
    _setup(monkeypatch)
    # empty flaresolverr/lidarr URLs -> "not configured", no network call for them
    monkeypatch.setattr(mod, "get_config", lambda s: {"flaresolverr_url": "", "lidarr_url": ""})
    _FakeClient.behavior = {"musicbrainz": ("resp", 200)}  # only MB should be probed
    u = TestClient(app).get("/api/health/upstreams").json()["upstreams"]
    assert u["flaresolverr"] == {"ok": False, "latency_ms": 0, "detail": "not configured"}
    assert u["lidarr"] == {"ok": False, "latency_ms": 0, "detail": "not configured"}
    assert u["musicbrainz"]["ok"] is True
