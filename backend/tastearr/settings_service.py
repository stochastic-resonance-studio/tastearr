from sqlmodel import Session, select
from tastearr.config import get_settings
from tastearr.models import AppSetting

EDITABLE_KEYS = ["lidarr_url", "lidarr_api_key", "flaresolverr_url", "year_from", "year_to",
                 "sources", "genre_excludes", "refresh_cron", "auto_approve", "discogs_token",
                 "love_bonus"]


# Credentials: never sent back to the client, and a blank value on write means
# "keep the stored one" (the UI can't echo what it was never given).
SECRET_KEYS = ["lidarr_api_key", "discogs_token"]


def parse_list(value: str) -> list[str]:
    return [p.strip() for p in value.split(",") if p.strip()]


def year_range(cfg: dict) -> list[int]:
    """Expand the year_from/year_to config into an inclusive list of years.

    Returns [] on missing/non-integer bounds; swaps if from > to.
    """
    try:
        lo = int(cfg.get("year_from", ""))
        hi = int(cfg.get("year_to", ""))
    except (ValueError, TypeError):
        return []
    if lo > hi:
        lo, hi = hi, lo
    return list(range(lo, hi + 1))


def get_config(session: Session) -> dict[str, str]:
    env = get_settings()
    cfg = {k: str(getattr(env, k)) for k in EDITABLE_KEYS}
    for row in session.exec(select(AppSetting)).all():
        if row.key in EDITABLE_KEYS:
            cfg[row.key] = row.value
    return cfg


def public_config(session: Session) -> dict[str, str]:
    """get_config() safe to return over the API: secrets blanked, plus a
    `<key>_set` flag so the UI can show whether one is stored."""
    cfg = get_config(session)
    for k in SECRET_KEYS:
        cfg[f"{k}_set"] = "true" if cfg[k] else "false"
        cfg[k] = ""
    return cfg


def set_config(session: Session, updates: dict[str, str]) -> None:
    for k, v in updates.items():
        if k not in EDITABLE_KEYS:
            continue
        if k in SECRET_KEYS and not str(v).strip():
            continue
        row = session.get(AppSetting, k)
        if row:
            row.value = str(v)
        else:
            row = AppSetting(key=k, value=str(v))
        session.add(row)
    session.commit()
