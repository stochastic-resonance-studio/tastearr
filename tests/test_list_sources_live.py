"""Parse tests for the real ranked list sources, run against captured fixtures.

Each fixture is raw HTML saved from the live year-end list page. These assert
the registry's selectors still extract a clean ranked list — if a site changes
its markup, the matching test fails loudly rather than the source silently
yielding zero suggestions in production.
"""
from pathlib import Path

from tastearr.sources.registry import LIST_SOURCES
from tastearr.sources.listsource import parse_list_source

FIX = Path(__file__).parent / "fixtures"


def _spec(name):
    return next(s for s in LIST_SOURCES if s.name == name)


def test_consequence_parses_ranked_list():
    rows = parse_list_source((FIX / "consequence_2024.html").read_text(), _spec("consequence"))
    assert len(rows) == 50
    assert all(r.artist and r.album for r in rows)
    assert all(r.source == "consequence" for r in rows)
    # explicit rank element (page is a 50->1 countdown); #1 is Charli XCX - Brat
    top = next(r for r in rows if r.rank == 1)
    assert top.artist == "Charli XCX" and top.album == "Brat"


def test_sentireascoltare_parses_ranked_list_with_scores():
    rows = parse_list_source(
        (FIX / "sentireascoltare_2024.html").read_text(), _spec("sentireascoltare"))
    assert len(rows) == 10
    assert all(r.artist and r.album for r in rows)
    assert all(r.source == "sentireascoltare" for r in rows)
    top = next(r for r in rows if r.rank == 1)
    assert top.artist == "The Cure" and top.album == "Songs of a Lost World"
    assert top.score == 7.8  # score_selector pulls the critics' vote


def test_ondarock_parses_ranked_list():
    rows = parse_list_source((FIX / "ondarock_2024.html").read_text(), _spec("ondarock"))
    assert len(rows) >= 40
    assert all(r.artist and r.album for r in rows)
    assert all(r.source == "ondarock" for r in rows)
    assert rows[0].rank == 1 and rows[0].artist == "Beth Gibbons"
    assert rows[0].album == "Lives Outgrown"


def test_uproxx_parses_via_title_self():
    rows = parse_list_source((FIX / "uproxx_2024.html").read_text(), _spec("uproxx"))
    assert len(rows) >= 50
    assert all(r.artist and r.album for r in rows)
    assert all(r.source == "uproxx" for r in rows)
    # alphabetical list -> a known entry appears with clean artist/album
    by = {r.artist: r.album for r in rows}
    assert by.get("Waxahatchee") == "Tigers Blood"


def test_lineofbestfit_parses_with_rank_prefix_and_by_split():
    rows = parse_list_source((FIX / "lineofbestfit_2024.html").read_text(), _spec("lineofbestfit"))
    assert len(rows) == 50
    assert all(r.artist and r.album for r in rows)
    assert all(r.source == "lineofbestfit" for r in rows)
    # leading rank is the TRUE (countdown) rank, not inverted positional
    top = next(r for r in rows if r.rank == 1)
    assert top.artist == "Cassandra Jenkins" and top.album == "My Light, My Destroyer"


def test_quietus_parses_page_with_tolerant_element_rank():
    # one saved page (20 of 100); the full list is assembled at fetch time via
    # multi-page (covered by test_fetch_multipage_* in test_listsource).
    rows = parse_list_source((FIX / "quietus_2024.html").read_text(), _spec("quietus"))
    assert len(rows) == 20
    assert all(r.artist and r.album for r in rows)
    assert all(r.source == "quietus" for r in rows)
    first = rows[0]
    assert first.rank == 100                       # ".number" == "100." parsed tolerantly
    assert first.artist == "Fergus Jones" and first.album == "Ephemera"
