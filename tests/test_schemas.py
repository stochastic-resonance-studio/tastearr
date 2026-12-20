from tastearr.schemas import RawAlbum, MBResolution


def test_rawalbum_defaults():
    a = RawAlbum(source="aoty", rank=1, artist="X", album="Y", score=95.0)
    assert a.genres == []


def test_mbresolution():
    r = MBResolution(artist_mbid="a", artist_name="X", album_mbid="b",
                     confidence="high", mb_score=100)
    assert r.confidence == "high"


def test_rawalbum_collapses_internal_whitespace():
    # Scrapers sometimes emit doubled spaces ("The  Weird and Wonderful"); collapse
    # so they don't leak into stored artist/album and downstream matching.
    a = RawAlbum(source="metacritic", rank=1,
                 artist="  Randy   Newman ", album="The  Weird and Wonderful")
    assert a.artist == "Randy Newman"
    assert a.album == "The Weird and Wonderful"
