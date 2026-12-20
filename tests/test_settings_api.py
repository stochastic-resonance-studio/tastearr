import pytest
import httpx
import respx
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool
from tastearr.main import app
from tastearr.db import get_session


@pytest.fixture
def client():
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


def test_get_then_put_settings(client):
    assert "year_from" in client.get("/api/settings").json()
    r = client.put("/api/settings", json={"year_from": "2099", "year_to": "2100"})
    assert r.json()["year_from"] == "2099" and r.json()["year_to"] == "2100"


@respx.mock
def test_test_connection(client):
    respx.get("http://lidarr/api/v1/system/status").mock(
        return_value=httpx.Response(200, json={})
    )
    r = client.post(
        "/api/settings/test-connection",
        json={"lidarr_url": "http://lidarr", "lidarr_api_key": "k"},
    )
    assert r.json()["ok"] is True


def test_get_sources_lists_registry(client):
    names = {s["name"] for s in client.get("/api/sources").json()}
    assert {"aoty", "pitchfork", "consequence"} <= names


def test_get_settings_never_returns_secrets(client):
    client.put("/api/settings", json={"lidarr_api_key": "SECRETKEY", "discogs_token": "SECRETTOK"})
    for r in (client.get("/api/settings"), client.put("/api/settings", json={})):
        body = r.json()
        assert "SECRETKEY" not in r.text and "SECRETTOK" not in r.text
        assert body["lidarr_api_key"] == "" and body["discogs_token"] == ""
        assert body["lidarr_api_key_set"] == "true" and body["discogs_token_set"] == "true"


def test_unset_secret_reports_false(client):
    assert client.get("/api/settings").json()["discogs_token_set"] == "false"


def test_blank_secret_on_put_keeps_stored_value(client):
    from tastearr.settings_service import get_config
    client.put("/api/settings", json={"lidarr_api_key": "SECRETKEY"})
    client.put("/api/settings", json={"lidarr_api_key": "", "year_from": "2001"})
    session = next(app.dependency_overrides[get_session]())
    assert get_config(session)["lidarr_api_key"] == "SECRETKEY"


@respx.mock
def test_test_connection_blank_key_uses_stored_key_for_stored_url(client):
    route = respx.get("http://lidarr/api/v1/system/status").mock(
        return_value=httpx.Response(200, json={})
    )
    client.put("/api/settings", json={"lidarr_url": "http://lidarr", "lidarr_api_key": "SECRETKEY"})
    r = client.post(
        "/api/settings/test-connection",
        json={"lidarr_url": "http://lidarr", "lidarr_api_key": ""},
    )
    assert r.json()["ok"] is True
    assert route.calls.last.request.headers["X-Api-Key"] == "SECRETKEY"


@respx.mock
def test_test_connection_never_sends_stored_key_to_other_url(client):
    route = respx.get("http://evil/api/v1/system/status").mock(
        return_value=httpx.Response(200, json={})
    )
    client.put("/api/settings", json={"lidarr_url": "http://lidarr", "lidarr_api_key": "SECRETKEY"})
    client.post(
        "/api/settings/test-connection",
        json={"lidarr_url": "http://evil", "lidarr_api_key": ""},
    )
    for call in route.calls:
        assert "SECRETKEY" not in str(call.request.headers)


def test_put_invalid_cron_is_rejected_and_not_stored(client):
    before = client.get("/api/settings").json()["refresh_cron"]
    r = client.put("/api/settings", json={"refresh_cron": "every monday", "year_from": "1999"})
    assert r.status_code == 422
    after = client.get("/api/settings").json()
    assert after["refresh_cron"] == before and after["year_from"] != "1999"


def test_put_cron_reschedules_running_job(client, monkeypatch):
    import tastearr.scheduler as sched
    seen = []
    monkeypatch.setattr(sched, "reschedule", lambda cron: seen.append(cron))
    client.put("/api/settings", json={"refresh_cron": "30 2 * * *"})
    assert seen == ["30 2 * * *"]
