from sqlmodel import SQLModel, Session, create_engine
from tastearr.settings_service import get_config, set_config, parse_list, year_range, EDITABLE_KEYS


def _s():
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    return Session(eng)


def test_env_default_then_db_override():
    with _s() as s:
        cfg = get_config(s)
        assert "year_from" in cfg and "year_to" in cfg  # from env defaults
        set_config(s, {"year_from": "2030", "year_to": "2032"})
        cfg = get_config(s)
        assert cfg["year_from"] == "2030" and cfg["year_to"] == "2032"


def test_year_range_inclusive():
    assert year_range({"year_from": "2024", "year_to": "2026"}) == [2024, 2025, 2026]


def test_year_range_single_year():
    assert year_range({"year_from": "2025", "year_to": "2025"}) == [2025]


def test_year_range_swaps_when_reversed():
    assert year_range({"year_from": "2026", "year_to": "2024"}) == [2024, 2025, 2026]


def test_year_range_invalid_is_empty():
    assert year_range({"year_from": "", "year_to": "2026"}) == []
    assert year_range({"year_from": "abc", "year_to": "2026"}) == []
    assert year_range({}) == []


def test_set_config_ignores_unknown_keys():
    with _s() as s:
        set_config(s, {"totally_unknown": "x"})
        assert "totally_unknown" not in get_config(s)


def test_parse_list():
    assert parse_list("a, b ,,c") == ["a", "b", "c"]


def test_discogs_token_is_editable():
    assert "discogs_token" in EDITABLE_KEYS


def test_default_sources_enable_every_registered_source(monkeypatch):
    from tastearr.config import Settings
    from tastearr.sources.registry import all_sources
    monkeypatch.delenv("SOURCES", raising=False)
    default = Settings(_env_file=None).sources.split(",")
    assert default == [s.name for s in all_sources()]
