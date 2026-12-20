import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from tastearr import scheduler
from tastearr.auth import require_auth
from tastearr.db import get_session
from tastearr.settings_service import get_config, public_config, set_config
from tastearr.clients.lidarr import LidarrClient
from tastearr.sources.registry import all_sources, SourceInfo

router = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])


class TestConnBody(BaseModel):
    lidarr_url: str
    lidarr_api_key: str = ""


@router.get("/settings")
def read(session: Session = Depends(get_session)):
    return public_config(session)


@router.get("/sources")
def sources() -> list[SourceInfo]:
    return all_sources()


@router.put("/settings")
def update(updates: dict, session: Session = Depends(get_session)):
    if "refresh_cron" in updates:
        err = scheduler.cron_error(str(updates["refresh_cron"]))
        if err:
            raise HTTPException(422, f"invalid refresh_cron: {err}")
    set_config(session, updates)
    cfg = public_config(session)
    if "refresh_cron" in updates:
        scheduler.reschedule(cfg["refresh_cron"])
    return cfg


@router.post("/settings/test-connection")
def test_conn(body: TestConnBody, session: Session = Depends(get_session)):
    key = body.lidarr_api_key
    if not key:
        # The UI never holds the stored key. Fall back to it only for the
        # stored URL, so a changed URL can't be used to exfiltrate the key.
        cfg = get_config(session)
        if body.lidarr_url.rstrip("/") == cfg["lidarr_url"].rstrip("/"):
            key = cfg["lidarr_api_key"]
    with httpx.Client() as c:
        ok = LidarrClient(body.lidarr_url, key, c).test_connection()
    return {"ok": ok}
