import threading

from fastapi import APIRouter, Depends
from sqlmodel import Session, select, func

from tastearr.auth import require_auth
from tastearr.db import get_session
from tastearr.models import Suggestion
from tastearr.backfill import current_year
from tastearr.runner import (
    STATUS, refresh_job, BACKFILL, backfill_job,
    discover_job, backfill_year_job, load_floors,
)

router = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])


def _busy() -> bool:
    """A weekly refresh and any backfill job both hammer MusicBrainz at 1 req/sec;
    only one may run at a time."""
    return STATUS["running"] or BACKFILL["running"]


@router.post("/refresh")
def refresh():
    if _busy():
        return {"started": False, "reason": "already running"}
    STATUS["running"] = True
    threading.Thread(target=refresh_job, daemon=True).start()
    return {"started": True}


@router.get("/refresh/status")
def status():
    return STATUS


@router.post("/refresh/backfill")
def start_backfill():
    if _busy():
        return {"started": False, "reason": "already running"}
    BACKFILL["running"] = True
    threading.Thread(target=backfill_job, daemon=True).start()
    return {"started": True}


@router.get("/refresh/backfill/status")
def backfill_status():
    return BACKFILL


@router.post("/refresh/backfill/discover")
def start_discover():
    if _busy():
        return {"started": False, "reason": "already running"}
    BACKFILL["running"] = True
    threading.Thread(target=discover_job, daemon=True).start()
    return {"started": True}


@router.post("/refresh/backfill/year/{year}")
def start_backfill_year(year: int):
    if _busy():
        return {"started": False, "reason": "already running"}
    BACKFILL["running"] = True
    threading.Thread(target=backfill_year_job, args=(year,), daemon=True).start()
    return {"started": True}


@router.get("/refresh/backfill/overview")
def backfill_overview(session: Session = Depends(get_session)):
    floors = load_floors(session)
    counts = {y: n for y, n in
              session.exec(select(Suggestion.year, func.count()).group_by(Suggestion.year)).all()}
    years = []
    if floors:
        min_year = min(floors.values())
        for y in range(current_year(), min_year - 1, -1):
            years.append({"year": y, "count": counts.get(y, 0)})
    return {"discovered": floors is not None, "floors": floors, "years": years, "job": BACKFILL}
