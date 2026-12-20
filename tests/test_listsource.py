import httpx
import respx
from pathlib import Path
from tastearr.sources.listsource import ListSourceSpec, parse_list_source, fetch_list_source

FIX = (Path(__file__).parent / "fixtures" / "listsource_synthetic.html").read_text()

SPEC = ListSourceSpec(
    name="synthetic", label="Synthetic",
    url_template="https://example.test/best-{year}/",
    row_selector="li.row", album_selector="em.album", artist_selector="span.artist",
)


def test_parse_extracts_rows_with_positional_rank():
    rows = parse_list_source(FIX, SPEC)
    # the orphan row (no artist) is skipped
    assert [r.artist for r in rows] == ["First Artist", "Second Artist"]
    assert rows[0].album == "First Album" and rows[0].rank == 1
    # whitespace inside the album is collapsed by the RawAlbum validator
    assert rows[1].album == "Second Album" and rows[1].rank == 2
    assert rows[0].source == "synthetic" and rows[0].score is None


def test_parse_infers_artist_when_no_artist_selector():
    # artist_selector=None: artist is the row's full text with the album stripped.
    spec = ListSourceSpec(
        name="synthetic", label="Synthetic",
        url_template="https://example.test/best-{year}/",
        row_selector="li.row", album_selector="em.album", artist_selector=None,
    )
    rows = parse_list_source(FIX, spec)
    # the orphan row (album == full row text -> empty artist) is skipped
    assert [r.artist for r in rows] == ["First Artist", "Second Artist"]
    assert rows[0].album == "First Album"


def test_parse_title_selector_splits_artist_and_album():
    # title_selector mode: artist + album come from ONE element's text, split on
    # the first spaced dash. Separator glyph varies (em/en/hyphen); a leading
    # rank number lives in a separate element, so it must NOT leak into artist.
    html = """<ul>
      <li class="row"><span class="n">1</span><h2 class="t">Kim Deal — Nobody Loves You More</h2></li>
      <li class="row"><span class="n">2</span><h2 class="t">Cindy Lee - Diamond Jubilee</h2></li>
      <li class="row"><span class="n">3</span><h2 class="t">The Cure – Songs of a Lost World</h2></li>
      <li class="row"><span class="n">4</span><h2 class="t">No Separator Here</h2></li>
    </ul>"""
    spec = ListSourceSpec(
        name="t", label="T", url_template="https://x/{year}",
        row_selector="li.row", album_selector="h2.t", title_selector="h2.t",
        rank_mode="element", rank_selector="span.n",
    )
    rows = parse_list_source(html, spec)
    # the no-separator row yields empty album and is skipped
    assert [(r.rank, r.artist, r.album) for r in rows] == [
        (1, "Kim Deal", "Nobody Loves You More"),
        (2, "Cindy Lee", "Diamond Jubilee"),
        (3, "The Cure", "Songs of a Lost World"),
    ]


def test_parse_title_self_splits_the_row_element_text():
    # title_self: the row element ITSELF is the "Artist – Album" heading (no
    # descendant holds it), so the engine splits the row's own text.
    html = """<div>
      <h2>Kim Deal — Nobody Loves You More</h2>
      <h2>Section header no dash</h2>
      <h2>The Cure – Songs of a Lost World</h2>
    </div>"""
    spec = ListSourceSpec(
        name="t", label="T", url_template="https://x/{year}",
        row_selector="h2", album_selector="em", title_self=True,
    )
    rows = parse_list_source(html, spec)
    assert [(r.artist, r.album) for r in rows] == [
        ("Kim Deal", "Nobody Loves You More"),
        ("The Cure", "Songs of a Lost World"),
    ]


def test_parse_rank_prefix_and_album_first_by_separator():
    # "<rank> Album by Artist": rank_prefix captures the leading (countdown) rank,
    # title_sep=" by " + title_album_first recover artist/album in the right order.
    html = """<div>
      <h2>50 Free Energy by Dummy</h2>
      <h2>1 My Light, My Destroyer by Cassandra Jenkins</h2>
    </div>"""
    spec = ListSourceSpec(
        name="t", label="T", url_template="https://x/{year}",
        row_selector="h2", album_selector="x",
        title_self=True, title_sep=" by ", title_album_first=True, rank_prefix=True,
    )
    rows = parse_list_source(html, spec)
    assert [(r.rank, r.artist, r.album) for r in rows] == [
        (50, "Dummy", "Free Energy"),
        (1, "Cassandra Jenkins", "My Light, My Destroyer"),
    ]


@respx.mock
def test_fetch_substitutes_year_and_404_returns_empty():
    respx.get("https://example.test/best-2099/").mock(return_value=httpx.Response(404))
    with httpx.Client() as c:
        assert fetch_list_source(2099, SPEC, c, "http://fs") == []


def test_album_first_splits_on_last_separator_when_album_contains_it():
    # "Album by Artist" where the album title itself contains " by ": split on the
    # LAST separator so the artist is recovered intact.
    html = '<div><h2>12 Surrounded by Time by Nubya Garcia</h2></div>'
    spec = ListSourceSpec(
        name="t", label="T", url_template="https://x/{year}", row_selector="h2",
        album_selector="x", title_self=True, title_sep=" by ", title_album_first=True,
        rank_prefix=True,
    )
    rows = parse_list_source(html, spec)
    assert (rows[0].rank, rows[0].artist, rows[0].album) == (12, "Nubya Garcia", "Surrounded by Time")


def test_element_rank_takes_first_digit_run_only():
    # a rank node with extra numbers ("100. (up 5)") must parse to 100, not 1005.
    html = '<div><div class="row"><span class="n">100. (up 5)</span>' \
           '<span class="a">Artist</span><em class="al">Album</em></div></div>'
    spec = ListSourceSpec(
        name="t", label="T", url_template="https://x/{year}", row_selector="div.row",
        album_selector="em.al", artist_selector="span.a",
        rank_mode="element", rank_selector="span.n",
    )
    assert parse_list_source(html, spec)[0].rank == 100


@respx.mock
def test_fetch_multipage_concatenates_and_stops_on_empty_page():
    spec = ListSourceSpec(
        name="mp", label="MP", url_template="https://ex.test/list-{year}/",
        row_selector="li.row", album_selector="em.album", artist_selector="span.artist",
        pages=4, page_suffix="/{page}/",
    )
    def page(artist, album):
        return f'<ul><li class="row"><span class="artist">{artist}</span><em class="album">{album}</em></li></ul>'
    respx.get("https://ex.test/list-2024/").mock(return_value=httpx.Response(200, text=page("A", "1")))
    respx.get("https://ex.test/list-2024/2/").mock(return_value=httpx.Response(200, text=page("B", "2")))
    respx.get("https://ex.test/list-2024/3/").mock(return_value=httpx.Response(200, text="<ul></ul>"))
    with httpx.Client() as c:
        rows = fetch_list_source(2024, spec, c, "http://fs")
    # page 1 + page 2 concatenated; empty page 3 stops the loop; page 4 never fetched
    assert [(r.artist, r.album) for r in rows] == [("A", "1"), ("B", "2")]
    assert all(r.year == 2024 for r in rows)


@respx.mock
def test_fetch_sets_year_on_results():
    respx.get("https://example.test/best-2025/").mock(
        return_value=httpx.Response(200, text=FIX))
    with httpx.Client() as c:
        rows = fetch_list_source(2025, SPEC, c, "http://fs")
    assert rows and all(r.year == 2025 for r in rows)
