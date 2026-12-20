import tastearr.clients.page_links as pl
from tastearr.clients import page_links


def test_fetch_page_links_returns_canonical_links(monkeypatch):
    html = '<a href="https://boygenius.bandcamp.com/album/the-record?x=1">bc</a>' \
           '<a href="https://example.com/nope">no</a>'
    monkeypatch.setattr(page_links, "fetch_html", lambda *a, **k: html)
    links = page_links.fetch_page_links("http://src/detail", flaresolverr_url="http://fs", client=object())
    assert links == ["https://boygenius.bandcamp.com/album/the-record"]


def test_fetch_page_links_swallows_fetch_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(page_links, "fetch_html", boom)
    assert page_links.fetch_page_links("http://src", flaresolverr_url="http://fs", client=object()) == []
