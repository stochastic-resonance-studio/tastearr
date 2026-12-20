from pydantic import BaseModel

from tastearr.sources.listsource import ListSourceSpec

# Built-in sources that are not table-driven.
_BUILTINS = [
    ("aoty", "Album of the Year", True),
    ("metacritic", "Metacritic", False),
    ("pitchfork", "Pitchfork", False),
    ("bandcamp", "Bandcamp Daily", False),
]

# Table-driven ranked lists. Selectors + URL templates validated against live
# markup (fixtures in tests/fixtures/<name>_<year>.html, tests in
# tests/test_list_sources_live.py). Both use title_selector split-mode because
# each site renders "Artist – Album" in one heading with no isolating element.
#
# Templates target recent years; older years whose URL shape differs simply 404
# -> [] (harmless for forward-looking discovery). Six other candidate sources
# (stereogum, nme, rockit, guardian, rolling stone, the wire) were investigated
# and dropped: non-{year}-templatable URLs (post/CMS ids, publish-date slugs),
# JS-only galleries, or print/paywalled charts.
LIST_SOURCES: list[ListSourceSpec] = [
    ListSourceSpec(
        name="consequence", label="Consequence",
        url_template="https://consequence.net/list/best-albums-of-{year}-annual-report/",
        row_selector=".card-heading",
        album_selector="h2.list_title",          # unused in title mode; kept non-empty
        title_selector="h2.list_title",
        rank_mode="element", rank_selector=".list_number",
    ),
    ListSourceSpec(
        name="sentireascoltare", label="SentireAscoltare",
        url_template="https://www.sentireascoltare.com/classifica/migliori-album-{year}/",
        row_selector='.elementor-widget-heading:-soup-contains("Album consigliati")'
                     ' ~ .elementor-widget-wm_chart .wm_chart_row',
        album_selector=".wm_chart_row_album",     # unused in title mode; kept non-empty
        title_selector=".wm_chart_row_album",
        rank_mode="element", rank_selector=".wm_chart_row_rank",
        score_selector=".wm_chart_row_vote",
        needs_flaresolverr=True,                  # Cloudflare-gated
    ),
    ListSourceSpec(
        name="ondarock", label="OndaRock",
        # Italian. Archived per-year charts live at /classifiche/{year}/ (finalized
        # years). The in-progress current year sits at a bare URL and 301s here —
        # the engine doesn't follow it, so the current year just yields [] until
        # it's archived (its list isn't finished mid-year anyway).
        url_template="https://www.ondarock.it/classifiche/{year}/",
        row_selector=".sezione:has(h3:-soup-contains('PREFERITI DELLA REDAZIONE')) .riga",
        album_selector=".artista",                # unused in title mode; kept non-empty
        title_selector=".artista",
    ),
    ListSourceSpec(
        name="uproxx", label="Uproxx",
        url_template="https://uproxx.com/music/best-albums-{year}-list/",
        # rows ARE the <h2>Artist — <em>Album</em></h2> headings (no wrapper), so
        # split the heading's own text. The list is alphabetical (unranked); the
        # positional rank is nominal, like other list-only sources.
        row_selector="h2:has(em)",
        album_selector="em",                      # unused in title_self mode; kept non-empty
        title_self=True,
    ),
    ListSourceSpec(
        name="lineofbestfit", label="The Line of Best Fit",
        url_template="https://www.thelineofbestfit.com/features/articles/{year}-best-albums-ranked",
        # rows are <h2>50 Free Energy by Dummy</h2>: leading rank, then
        # "Album by Artist". rank_prefix captures the true (countdown) rank;
        # title_album_first + title_sep=" by " recover artist/album.
        row_selector='h2:-soup-contains(" by ")',
        album_selector="x",                       # unused in title_self mode; kept non-empty
        title_self=True, title_sep=" by ", title_album_first=True, rank_prefix=True,
    ),
    ListSourceSpec(
        name="quietus", label="The Quietus",
        url_template="https://thequietus.com/tq-charts/albums-of-the-year/"
                     "albums-of-the-year-best-albums-{year}-norman-records/",
        # 100 albums across 5 pages of 20; clean separate selectors and an
        # authoritative .number rank ("100." -> tolerant digit parse), so
        # multi-page concatenation needs no renumbering.
        row_selector="div.chart-entry-header",
        album_selector="h2 em", artist_selector="h2 a",
        rank_mode="element", rank_selector=".number",
        pages=5, page_suffix="/{page}/",
    ),
]


class SourceInfo(BaseModel):
    name: str
    label: str
    needs_flaresolverr: bool


def all_sources() -> list[SourceInfo]:
    infos = [SourceInfo(name=n, label=l, needs_flaresolverr=f) for n, l, f in _BUILTINS]
    infos += [SourceInfo(name=s.name, label=s.label, needs_flaresolverr=s.needs_flaresolverr)
              for s in LIST_SOURCES]
    return infos
