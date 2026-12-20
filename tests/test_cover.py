import httpx
import respx
from fastapi.testclient import TestClient

from tastearr.main import app


@respx.mock
def test_cover_fetches_caches_and_serves_from_disk(monkeypatch, tmp_path):
    monkeypatch.setattr("tastearr.routers.cover._cache_dir", lambda: str(tmp_path))
    route = respx.get(url__regex=r".*/release-group/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee/front-500").mock(
        return_value=httpx.Response(200, content=b"\xff\xd8\xffJPEG",
                                    headers={"content-type": "image/jpeg"}))
    c = TestClient(app)
    r = c.get("/api/cover/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    assert r.status_code == 200
    assert r.content == b"\xff\xd8\xffJPEG"
    assert r.headers["content-type"].startswith("image/jpeg")
    assert "max-age" in r.headers.get("cache-control", "")
    # second request is served from the disk cache — no new CAA fetch
    assert c.get("/api/cover/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee").status_code == 200
    assert route.call_count == 1
    assert (tmp_path / "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee.jpg").exists()


@respx.mock
def test_cover_404_is_negative_cached(monkeypatch, tmp_path):
    monkeypatch.setattr("tastearr.routers.cover._cache_dir", lambda: str(tmp_path))
    route = respx.get(url__regex=r".*/release-group/11111111-2222-3333-4444-555555555555/front-500").mock(
        return_value=httpx.Response(404))
    c = TestClient(app)
    assert c.get("/api/cover/11111111-2222-3333-4444-555555555555").status_code == 404
    assert c.get("/api/cover/11111111-2222-3333-4444-555555555555").status_code == 404
    assert route.call_count == 1  # negative-cached, not re-fetched
    assert (tmp_path / "11111111-2222-3333-4444-555555555555.none").exists()


def test_cover_rejects_non_mbid():
    c = TestClient(app)
    # non hex/dash chars are rejected before any filesystem/network access
    assert c.get("/api/cover/not_a_mbid!").status_code == 404


def test_cover_route_is_unauthenticated(monkeypatch):
    # even with APP_PASSWORD set, the cover route must not require the header
    monkeypatch.setenv("APP_PASSWORD", "secret")
    c = TestClient(app)
    # a bad mbid returns 404 (not 401) — proving auth isn't gating this route
    assert c.get("/api/cover/bad!").status_code == 404
