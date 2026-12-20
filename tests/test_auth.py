from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient
from tastearr.auth import require_auth
import tastearr.auth as authmod


def _app():
    app = FastAPI()
    @app.get("/protected", dependencies=[Depends(require_auth)])
    def protected():
        return {"ok": True}
    return app


def test_open_when_no_password(monkeypatch):
    monkeypatch.setattr(authmod, "get_settings", lambda: type("S", (), {"app_password": ""})())
    assert TestClient(_app()).get("/protected").status_code == 200


def test_requires_header_when_set(monkeypatch):
    monkeypatch.setattr(authmod, "get_settings", lambda: type("S", (), {"app_password": "secret"})())
    c = TestClient(_app())
    assert c.get("/protected").status_code == 401
    assert c.get("/protected", headers={"X-App-Password": "secret"}).status_code == 200


def test_wrong_password_rejected(monkeypatch):
    monkeypatch.setattr(authmod, "get_settings", lambda: type("S", (), {"app_password": "secret"})())
    c = TestClient(_app())
    assert c.get("/protected", headers={"X-App-Password": "secreT"}).status_code == 401


def test_weak_password_warning():
    assert authmod.weak_password_reason("") is not None
    assert authmod.weak_password_reason("change-me") is not None
    assert authmod.weak_password_reason("a-real-password") is None
