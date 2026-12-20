import httpx
from tastearr.runner import build_source_fetchers
from tastearr.sources.registry import LIST_SOURCES


def test_build_source_fetchers_registers_list_sources():
    with httpx.Client() as c:
        fetchers = build_source_fetchers({"flaresolverr_url": "http://fs"}, c)
    assert "aoty" in fetchers
    for spec in LIST_SOURCES:
        assert spec.name in fetchers
        assert callable(fetchers[spec.name])
