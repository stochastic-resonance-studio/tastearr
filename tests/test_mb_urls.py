from tastearr.clients.mb_urls import canonicalize_external_url, discogs_url


def test_discogs_release_variants_canonicalize():
    for raw in [
        "https://www.discogs.com/release/12345-Some-Slug",
        "https://www.discogs.com/it/release/12345-Some-Slug",
        "http://api.discogs.com/releases/12345",
        "https://www.discogs.com/release/12345?anv=x",
    ]:
        assert canonicalize_external_url(raw) == "https://www.discogs.com/release/12345"


def test_discogs_master_variants_canonicalize():
    assert canonicalize_external_url("https://www.discogs.com/master/view/999") == "https://www.discogs.com/master/999"
    assert canonicalize_external_url("https://www.discogs.com/it/master/999-Name") == "https://www.discogs.com/master/999"


def test_non_discogs_returns_none():
    assert canonicalize_external_url("https://example.com/foo") is None
    assert canonicalize_external_url("not a url") is None


def test_discogs_url_builder():
    assert discogs_url("master", 2036185) == "https://www.discogs.com/master/2036185"
    assert discogs_url("release", 42) == "https://www.discogs.com/release/42"


from tastearr.clients.mb_urls import extract_external_links


def test_bandcamp_and_spotify_canonicalize():
    assert canonicalize_external_url("https://boygenius.bandcamp.com/album/the-record?from=x") \
        == "https://boygenius.bandcamp.com/album/the-record"
    assert canonicalize_external_url("http://artist.bandcamp.com/album/foo/") \
        == "https://artist.bandcamp.com/album/foo"
    assert canonicalize_external_url("https://open.spotify.com/intl-it/album/6mAScY3wvz2wZQC5Fk2fnq?si=z") \
        == "https://open.spotify.com/album/6mAScY3wvz2wZQC5Fk2fnq"
    assert canonicalize_external_url("https://open.spotify.com/album/1abc") \
        == "https://open.spotify.com/album/1abc"


def test_extract_external_links_keeps_only_known_providers():
    html = '''
      <a href="https://boygenius.bandcamp.com/album/the-record">bc</a>
      <a href="https://www.discogs.com/release/123-x">dg</a>
      <a href="https://open.spotify.com/album/1abc">sp</a>
      <a href="https://example.com/nope">no</a>
      <a href="https://boygenius.bandcamp.com/album/the-record">dup</a>
    '''
    links = extract_external_links(html)
    assert "https://boygenius.bandcamp.com/album/the-record" in links
    assert any("discogs.com/release/123" in x for x in links)
    assert any("open.spotify.com/album/1abc" in x for x in links)
    assert all("example.com" not in x for x in links)
    assert len(links) == 3   # deduped
