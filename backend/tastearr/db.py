import os
from sqlalchemy import event, text
from sqlmodel import SQLModel, Session, create_engine
from tastearr.config import get_settings
from tastearr import models  # noqa: F401 — register tables

_settings = get_settings()
_url = _settings.db_path
engine = create_engine(f"sqlite:///{_url}", connect_args={"check_same_thread": False})


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, _rec):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA busy_timeout=5000")
    cur.close()


def _ensure_columns() -> None:
    """Idempotently add columns introduced after a DB was first created.
    SQLModel.create_all never ALTERs an existing table."""
    with engine.connect() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(suggestion)"))}
        if cols and "album_mbid" not in cols:
            conn.execute(text("ALTER TABLE suggestion ADD COLUMN album_mbid VARCHAR DEFAULT ''"))
        if cols and "source_details" not in cols:
            conn.execute(text("ALTER TABLE suggestion ADD COLUMN source_details JSON DEFAULT '[]'"))
        if cols and "lidarr_state" not in cols:
            conn.execute(text("ALTER TABLE suggestion ADD COLUMN lidarr_state VARCHAR DEFAULT 'absent'"))
        ucols = {row[1] for row in conn.execute(text("PRAGMA table_info(unmatcheditem)"))}
        if ucols and "detail_url" not in ucols:
            conn.execute(text("ALTER TABLE unmatcheditem ADD COLUMN detail_url VARCHAR"))
        acols = {row[1] for row in conn.execute(text("PRAGMA table_info(albumdetail)"))}
        if acols and "album_genres" not in acols:
            conn.execute(text("ALTER TABLE albumdetail ADD COLUMN album_genres JSON DEFAULT '[]'"))
        if acols and "deezer_album_id" not in acols:
            conn.execute(text("ALTER TABLE albumdetail ADD COLUMN deezer_album_id INTEGER"))
        conn.commit()


def init_db() -> None:
    if _url != ":memory:":
        os.makedirs(os.path.dirname(_url) or ".", exist_ok=True)
    SQLModel.metadata.create_all(engine)
    _ensure_columns()
    _seed_genre_prefs()


def _seed_genre_prefs() -> None:
    """Migrate legacy GENRE_EXCLUDES into Block tiers, once."""
    import contextlib
    from tastearr.profile import seed_genre_prefs_from_excludes
    from tastearr.settings_service import get_config, parse_list
    with contextlib.suppress(Exception), Session(engine) as s:
        excludes = parse_list(get_config(s).get("genre_excludes", ""))
        seed_genre_prefs_from_excludes(s, excludes)


def get_session():
    with Session(engine) as session:
        yield session
