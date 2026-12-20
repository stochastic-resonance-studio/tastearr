from tastearr.sources.registry import all_sources, LIST_SOURCES


def test_all_sources_includes_builtins_and_list_sources():
    names = {s.name for s in all_sources()}
    assert {"aoty", "metacritic", "pitchfork", "bandcamp"} <= names
    for spec in LIST_SOURCES:
        assert spec.name in names


def test_source_info_has_label_and_flaresolverr_flag():
    aoty = next(s for s in all_sources() if s.name == "aoty")
    assert aoty.label and isinstance(aoty.needs_flaresolverr, bool)
