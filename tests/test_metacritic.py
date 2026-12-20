from pathlib import Path
from tastearr.sources.metacritic import parse_metacritic

FIX = Path(__file__).parent / "fixtures" / "metacritic_2025.html"


def test_parse_metacritic():
    rows = parse_metacritic(FIX.read_text())
    assert len(rows) == 3
    assert rows[0].artist == "Band Alpha" and rows[0].album == "Album Alpha"
    assert rows[0].score == 89.0 and rows[0].rank == 1 and rows[0].source == "metacritic"
    assert rows[1].rank == 2
    assert rows[1].score == 84.0


def test_parse_metacritic_tbd_score():
    """Verify that 'tbd' scores are parsed as None (robustness guard)."""
    rows = parse_metacritic(FIX.read_text())
    assert len(rows) == 3
    row3 = rows[2]
    assert row3.album == "Album Gamma"
    assert row3.artist == "Band Gamma"
    assert row3.score is None, "tbd score should be None"
    assert row3.rank == 3


def test_metacritic_captures_detail_url():
    from tastearr.sources.metacritic import parse_metacritic
    html = '''<div class="clamp-summary-wrap">
      <a class="title" href="/music/album-y/artist-x"><h3>Album Y</h3></a>
      <span class="artist">by Artist X</span></div>'''
    rows = parse_metacritic(html)
    assert rows[0].detail_url == "https://www.metacritic.com/music/album-y/artist-x"
