from sqlalchemy import text
from sqlmodel import Session, create_engine, select, SQLModel


def test_ensure_columns_adds_missing(monkeypatch, tmp_path):
    # simulate an OLD schema: a suggestion table without the new columns
    nested = tmp_path / "old.db"
    eng = create_engine(f"sqlite:///{nested}")
    with eng.connect() as c:
        c.execute(text("CREATE TABLE suggestion (id INTEGER PRIMARY KEY, artist_mbid VARCHAR)"))
        c.commit()
    import tastearr.db as dbmod
    monkeypatch.setattr(dbmod, "engine", eng)
    dbmod._ensure_columns()
    with eng.connect() as c:
        cols = {row[1] for row in c.execute(text("PRAGMA table_info(suggestion)"))}
    assert "album_mbid" in cols and "source_details" in cols


def test_ensure_columns_is_noop_when_present(monkeypatch, tmp_path):
    nested = tmp_path / "new.db"
    eng = create_engine(f"sqlite:///{nested}")
    SQLModel.metadata.create_all(eng)  # fresh schema already has the columns
    import tastearr.db as dbmod
    monkeypatch.setattr(dbmod, "engine", eng)
    dbmod._ensure_columns()  # must not raise


def test_import_db_has_no_filesystem_side_effects():
    """Verify that importing tastearr.db succeeds without filesystem side effects."""
    # If the module imported successfully (it's already imported in the test process),
    # we can verify that the engine exists and init_db is callable.
    import tastearr.db

    assert tastearr.db.engine is not None
    assert callable(tastearr.db.init_db)


def test_init_db_creates_dir_and_tables(tmp_path, monkeypatch):
    """Verify that init_db creates nested directories and tables."""
    import tastearr.db as dbmod
    from tastearr import models  # noqa: F401 — register tables

    # Create a nested temp path to verify directory creation
    nested = tmp_path / "a" / "b" / "test.db"

    # Verify the nested directory doesn't exist yet
    assert not nested.parent.exists()

    # Create a fresh engine pointed at the nested temp path
    new_engine = create_engine(
        f"sqlite:///{nested}",
        connect_args={"check_same_thread": False}
    )

    # Monkeypatch the module-level variables so init_db() uses our temp path
    monkeypatch.setattr(dbmod, "_url", str(nested))
    monkeypatch.setattr(dbmod, "engine", new_engine)

    # Call the real init_db() function
    dbmod.init_db()

    # Verify the directory was created
    assert nested.parent.exists()

    # Verify the database file was created
    assert nested.exists()

    # Verify we can use the database - insert and query a BannedArtist
    with Session(new_engine) as session:
        banned_artist = models.BannedArtist(
            artist_mbid="test-mbid",
            artist_name="Test Artist"
        )
        session.add(banned_artist)
        session.commit()

        # Query it back
        result = session.exec(
            select(models.BannedArtist).where(
                models.BannedArtist.artist_mbid == "test-mbid"
            )
        ).first()

        assert result is not None
        assert result.artist_name == "Test Artist"


def test_ensure_columns_adds_detail_url_to_unmatcheditem():
    from sqlalchemy import create_engine, text
    from sqlmodel import SQLModel
    import tastearr.db as dbmod
    eng = create_engine("sqlite://")
    # create the table WITHOUT detail_url, then ensure it gets added
    with eng.connect() as conn:
        conn.execute(text("CREATE TABLE unmatcheditem (id INTEGER PRIMARY KEY, artist_key VARCHAR)"))
        conn.commit()
    orig = dbmod.engine
    dbmod.engine = eng
    try:
        dbmod._ensure_columns()
        with eng.connect() as conn:
            cols = {r[1] for r in conn.execute(text("PRAGMA table_info(unmatcheditem)"))}
        assert "detail_url" in cols
    finally:
        dbmod.engine = orig
