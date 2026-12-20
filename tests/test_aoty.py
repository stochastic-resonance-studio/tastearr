from pathlib import Path
from tastearr.sources.aoty import parse_aoty

FIX = Path(__file__).parent / "fixtures" / "aoty_2025.html"
MALFORMED_FIX = Path(__file__).parent / "fixtures" / "aoty_malformed.html"


def test_parse_aoty_rows():
    rows = parse_aoty(FIX.read_text())
    assert len(rows) == 2
    a = rows[0]
    assert a.rank == 1 and a.artist == "Artist One" and a.album == "Album One"
    assert a.score == 91.0
    assert a.genres == ["Rock", "Post-Punk"]
    assert a.source == "aoty"


def test_parse_aoty_splits_on_first_dash():
    rows = parse_aoty(FIX.read_text())
    assert rows[1].artist == "Two" and rows[1].album == "Weird - Title"


def test_parse_aoty_tolerates_malformed_fields():
    """Verify parsing is resilient: one bad field doesn't nuke the entire page."""
    rows = parse_aoty(MALFORMED_FIX.read_text())
    assert len(rows) == 2, "Both rows should be parsed despite malformed fields"

    # Row 1: rank text "1." (malformed), score "NR" (malformed)
    row1 = rows[0]
    assert row1.rank == 1, "Rank should fall back to positional (len(out) + 1)"
    assert row1.score is None, "Score 'NR' should be None"
    assert row1.artist == "Good Artist"
    assert row1.album == "Good Album"
    assert row1.genres == ["Rock"]

    # Row 2: normal rank and score
    row2 = rows[1]
    assert row2.rank == 2
    assert row2.score == 85.0
    assert row2.artist == "Second"
    assert row2.album == "Album"
    assert row2.genres == ["Jazz"]


def test_aoty_captures_detail_url():
    from tastearr.sources.aoty import parse_aoty
    html = '''<div class="albumListRow">
      <h2 class="albumListTitle"><a href="/album/123-artist-x-album-y.php">Artist X - Album Y</a></h2>
      <span class="albumListRank">1</span></div>'''
    rows = parse_aoty(html)
    assert rows[0].detail_url == "https://www.albumoftheyear.org/album/123-artist-x-album-y.php"
