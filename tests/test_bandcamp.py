import httpx
import respx
from pathlib import Path

from tastearr.sources.bandcamp import parse_bandcamp, fetch_bandcamp, _roundup_links

FIX = (Path(__file__).parent / "fixtures" / "bandcamp_2024.html").read_text()


def test_parse_bandcamp_is_unranked():
    rows = parse_bandcamp(FIX)
    assert len(rows) == 16
    assert all(r.source == "bandcamp" for r in rows)
    # unranked firehose: sentinel rank, no score, but real artist + album
    assert all(r.rank == 9999 for r in rows)
    assert all(r.score is None for r in rows)
    assert all(r.artist and r.album for r in rows)
    assert rows[1].artist == "Baby Rose" and rows[1].album == "Slow Burn"


_HUB = """<html><body>
  <a href="/best-of-2024">Best of 2024</a>
  <a href="https://daily.bandcamp.com/best-of-2024/best-albums-a-f">A-F</a>
  <a href="/best-of-2024/best-jazz-2024">Jazz</a>
  <a href="/features/something-else">not a roundup</a>
</body></html>"""


def test_roundup_links_same_host_only():
    html = """<html><body>
      <a href="/best-of-2024">hub itself - excluded</a>
      <a href="/best-of-2024/best-jazz">relative roundup</a>
      <a href="https://daily.bandcamp.com/best-of-2024/best-metal">absolute same-host</a>
      <a href="https://evil.example.com/best-of-2024/phish">cross-host - excluded</a>
      <a href="//daily.bandcamp.com/best-of-2024/best-ambient">protocol-relative</a>
      <a href="/features/x">not a roundup - excluded</a>
    </body></html>"""
    links = _roundup_links(html, 2024)
    assert links == [
        "https://daily.bandcamp.com/best-of-2024/best-jazz",
        "https://daily.bandcamp.com/best-of-2024/best-metal",
        "https://daily.bandcamp.com/best-of-2024/best-ambient",
    ]


@respx.mock
def test_fetch_bandcamp_aggregates_dedups_and_sets_year():
    respx.get("https://daily.bandcamp.com/best-of-2024").mock(
        return_value=httpx.Response(200, text=_HUB))
    # both sub-roundups return the same fixture -> dedup collapses to 16 albums
    respx.get(url__regex=r".*/best-of-2024/.+").mock(
        return_value=httpx.Response(200, text=FIX))
    with httpx.Client() as c:
        rows = fetch_bandcamp(2024, c)
    assert len(rows) == 16                       # deduped across the two roundups
    assert all(r.year == 2024 for r in rows)
    assert all(r.rank == 9999 for r in rows)


@respx.mock
def test_fetch_bandcamp_404_returns_empty():
    respx.get("https://daily.bandcamp.com/best-of-2099").mock(
        return_value=httpx.Response(404))
    with httpx.Client() as c:
        assert fetch_bandcamp(2099, c) == []
