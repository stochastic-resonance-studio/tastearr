import httpx
import respx
from pathlib import Path
from tastearr.sources.pitchfork import parse_pitchfork, fetch_pitchfork

FIX = Path(__file__).parent / "fixtures" / "pitchfork_2025.html"


def test_parse_pitchfork_reads_album_from_em_element():
    # Pitchfork markup: <h2>Artist: <em>Album</em></h2>. The album lives in the
    # <em>, so parse from the element structure — never string-split the flattened
    # text (which mis-splits when the album title itself contains a colon, and
    # glues on trailing badges like "EP").
    rows = parse_pitchfork(FIX.read_text())
    by = {r.artist: r.album for r in rows}
    assert by["André 3000"] == "New Blue Sun"
    # colon INSIDE the album title is preserved, not used as the artist separator
    assert by["Jay Electronica"] == "Act II: The Patents of Nobility (The Turn)"
    # a trailing "EP" badge outside the <em> is dropped, not glued to the title
    assert by["Sofia Kourtesis"] == "Fresia Magdalena"
    # a "/" collaboration in the artist is left intact
    assert by["Rico Nasty / Kenny Beats"] == "Anger Management"
    # the section-header h2 (no <em>) is skipped
    assert "Section header with no album" not in by
    assert rows[0].artist == "André 3000" and rows[0].rank == 1 and rows[0].source == "pitchfork"


@respx.mock
def test_fetch_pitchfork_404_returns_empty():
    respx.get(url__regex=r".*best-albums-2099.*").mock(return_value=httpx.Response(404))
    with httpx.Client() as c:
        assert fetch_pitchfork(2099, c) == []
