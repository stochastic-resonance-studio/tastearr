import time

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from tastearr.auth import require_auth
from tastearr.db import get_session
from tastearr.settings_service import get_config
from tastearr.clients.lidarr import LidarrClient, LidarrArtist
from tastearr.models import Suggestion
from tastearr.profile import (build_profile, build_taste, load_genre_prefs, load_macro_prefs,
                              set_genre_tier, set_macro_tier, score_suggestion, LOVE_BONUS_DEFAULT,
                              love_bonus_from_config)

router = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])

_TIERS = {"love", "neutral", "block"}


def _configured(cfg: dict) -> bool:
    return bool(cfg.get("lidarr_url") and cfg.get("lidarr_api_key"))


def _library(cfg: dict) -> list[LidarrArtist]:
    with httpx.Client() as c:
        return LidarrClient(cfg["lidarr_url"], cfg["lidarr_api_key"], c).get_library()


def _album_years(cfg: dict) -> list[int]:
    with httpx.Client() as c:
        return LidarrClient(cfg["lidarr_url"], cfg["lidarr_api_key"], c).get_album_years()


# Pulling the whole Lidarr artist + album lists takes tens of seconds on big
# libraries, and every page load hits /api/profile (sidebar + Taste page).
_LIBRARY_CACHE: dict = {"key": None, "ts": 0.0, "data": None}
_LIBRARY_TTL = 600.0


def _library_snapshot(cfg: dict) -> tuple[list[LidarrArtist], list[int]]:
    key = (cfg["lidarr_url"], cfg["lidarr_api_key"])
    now = time.monotonic()
    if _LIBRARY_CACHE["key"] == key and now - _LIBRARY_CACHE["ts"] < _LIBRARY_TTL:
        return _LIBRARY_CACHE["data"]
    data = (_library(cfg), _album_years(cfg))  # raises on Lidarr errors: never cached
    _LIBRARY_CACHE.update(key=key, ts=now, data=data)
    return data


@router.get("/profile")
def profile(session: Session = Depends(get_session)):
    cfg = get_config(session)
    genre_prefs = load_genre_prefs(session)
    macro_prefs = load_macro_prefs(session)
    if not _configured(cfg):
        return build_taste([], [], genre_prefs, macro_prefs)
    try:
        artists, years = _library_snapshot(cfg)
    except Exception:  # noqa: BLE001 — Lidarr down: still return prefs-shaped payload
        artists, years = [], []
    return build_taste(artists, years, genre_prefs, macro_prefs)


class TierBody(BaseModel):
    genre: str
    tier: str


@router.put("/genre-prefs")
def set_pref(body: TierBody, session: Session = Depends(get_session)):
    if body.tier not in _TIERS:
        raise HTTPException(422, f"invalid tier: {body.tier}")
    tier = set_genre_tier(session, body.genre, body.tier)
    return {"genre": body.genre, "tier": tier}


class MacroTierBody(BaseModel):
    macro: str
    tier: str


@router.put("/macro-prefs")
def set_macro_pref(body: MacroTierBody, session: Session = Depends(get_session)):
    if body.tier not in _TIERS:
        raise HTTPException(422, f"invalid tier: {body.tier}")
    tier = set_macro_tier(session, body.macro, body.tier)
    return {"macro": body.macro, "tier": tier}


@router.post("/profile/rerank")
def rerank(session: Session = Depends(get_session)):
    cfg = get_config(session)
    if not _configured(cfg):
        return {"rescored": 0}
    try:
        weights = build_profile(_library(cfg))
    except Exception:  # noqa: BLE001
        return {"rescored": 0}
    genre_prefs = load_genre_prefs(session)
    macro_prefs = load_macro_prefs(session)
    love_bonus = love_bonus_from_config(cfg)
    n = 0
    for s in session.exec(select(Suggestion).where(Suggestion.state == "pending")).all():
        score, compat = score_suggestion(s.genres, weights, genre_prefs, macro_prefs, love_bonus)
        s.genre_match_score = score
        s.compatible = compat
        session.add(s)
        n += 1
    session.commit()
    return {"rescored": n}
