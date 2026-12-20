import httpx
from tastearr.clients.album_enrich import deezer_album_id, enrich_album


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_itunes_hit_returns_tracks_and_cover():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/search":
            return httpx.Response(200, json={"results": [
                {"collectionId": 1, "artistName": "Wrong Band", "collectionName": "Nope",
                 "artworkUrl100": "http://x/100x100bb.jpg"},
                {"collectionId": 2, "artistName": "Boygenius", "collectionName": "The Record",
                 "artworkUrl100": "http://x/a/100x100bb.jpg"},
            ]})
        if req.url.path == "/lookup":
            return httpx.Response(200, json={"results": [
                {"wrapperType": "collection", "collectionId": 2},
                {"wrapperType": "track", "trackNumber": 1, "trackName": "Without You Without Them", "trackTimeMillis": 82000},
                {"wrapperType": "track", "trackNumber": 2, "trackName": "$20", "trackTimeMillis": 200000},
            ]})
        raise AssertionError(f"unexpected {req.url}")

    enr = enrich_album("boygenius", "the record", client=_client(handler))
    assert enr is not None
    assert enr.source == "itunes"
    assert enr.artist == "Boygenius" and enr.album == "The Record"
    assert enr.cover_url == "http://x/a/1200x1200bb.jpg"
    assert [(t.position, t.title, t.length_ms) for t in enr.tracks] == [
        (1, "Without You Without Them", 82000), (2, "$20", 200000)]


def test_falls_back_to_deezer_when_itunes_has_no_match():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com" and req.url.path == "/search":
            return httpx.Response(200, json={"results": [
                {"collectionId": 9, "artistName": "Someone Else", "collectionName": "Other",
                 "artworkUrl100": "http://x/100x100bb.jpg"}]})
        if req.url.host == "api.deezer.com" and req.url.path == "/search/album":
            return httpx.Response(200, json={"data": [
                {"id": 42, "title": "the record", "artist": {"name": "Boygenius"},
                 "cover_xl": "http://d/xl.jpg"}]})
        if req.url.host == "api.deezer.com" and req.url.path == "/album/42":
            return httpx.Response(200, json={"tracks": {"data": [
                {"title": "Without You Without Them", "duration": 82, "track_position": None},
                {"title": "$20", "duration": 200, "track_position": None}]}})
        raise AssertionError(f"unexpected {req.url}")

    enr = enrich_album("boygenius", "the record", client=_client(handler))
    assert enr is not None and enr.source == "deezer"
    assert enr.cover_url == "http://d/xl.jpg"
    # track_position was null -> position from list order; duration seconds -> ms
    assert [(t.position, t.title, t.length_ms) for t in enr.tracks] == [
        (1, "Without You Without Them", 82000), (2, "$20", 200000)]


def test_returns_none_when_neither_matches():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/search" and req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.path == "/search/album":
            return httpx.Response(200, json={"data": [
                {"id": 1, "title": "Different", "artist": {"name": "Nobody"}, "cover_xl": "x"}]})
        raise AssertionError(f"unexpected {req.url}")

    assert enrich_album("boygenius", "the record", client=_client(handler)) is None


def test_network_error_returns_none():
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    assert enrich_album("x", "y", client=_client(handler)) is None


def test_itunes_error_falls_through_to_deezer():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com":
            raise httpx.ConnectError("itunes down")
        if req.url.path == "/search/album":
            return httpx.Response(200, json={"data": [
                {"id": 7, "title": "the record", "artist": {"name": "Boygenius"},
                 "cover_xl": "http://d/xl.jpg"}]})
        if req.url.path == "/album/7":
            return httpx.Response(200, json={"tracks": {"data": [
                {"title": "$20", "duration": 200, "track_position": 1}]}})
        raise AssertionError(f"unexpected {req.url}")
    enr = enrich_album("boygenius", "the record", client=_client(handler))
    assert enr is not None and enr.source == "deezer"
    assert enr.tracks[0].title == "$20"


from tastearr.clients.album_enrich import _parse_duration


def test_parse_duration_variants():
    assert _parse_duration("4:50") == 290000
    assert _parse_duration("1:02:03") == 3723000
    assert _parse_duration("") is None
    assert _parse_duration(None) is None
    assert _parse_duration("NA") is None


def _discogs_handler(*, with_tracks=True, artist="Boygenius", title="boygenius - The Record"):
    def handler(req: httpx.Request) -> httpx.Response:
        # iTunes + Deezer both miss so the chain reaches Discogs
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "api.deezer.com":
            return httpx.Response(200, json={"data": []})
        if req.url.host == "api.discogs.com" and req.url.path == "/database/search":
            assert req.headers.get("user-agent", "").startswith("Tastearr/")  # UA required
            return httpx.Response(200, json={"results": [
                {"id": 55, "type": "master"},              # skipped (not a release)
                {"id": 42, "type": "release", "title": title, "cover_image": "http://d/search.jpg"}]})
        if req.url.host == "api.discogs.com" and req.url.path == "/releases/42":
            tl = ([{"type_": "heading", "title": "Side A"},
                   {"type_": "track", "position": "1", "title": "$20", "duration": "4:02"},
                   {"type_": "track", "position": "2", "title": "Emily I'm Sorry", "duration": ""}]
                  if with_tracks else [])
            return httpx.Response(200, json={"title": "The Record",
                "artists": [{"name": artist}], "images": [{"uri": "http://d/release.jpg"}],
                "tracklist": tl})
        raise AssertionError(f"unexpected {req.url}")
    return handler


def test_discogs_used_when_itunes_and_deezer_miss():
    enr = enrich_album("Boygenius", "The Record", client=_client(_discogs_handler()))
    assert enr is not None and enr.source == "discogs"
    assert enr.cover_url == "http://d/release.jpg"                 # release image preferred
    assert [(t.position, t.title, t.length_ms) for t in enr.tracks] == [
        (1, "$20", 242000), (2, "Emily I'm Sorry", None)]         # heading skipped, blank dur → None


def test_discogs_guard_rejects_wrong_artist():
    enr = enrich_album("Boygenius", "The Record",
                       client=_client(_discogs_handler(artist="Someone Else")))
    assert enr is None


def test_discogs_token_threaded_into_request():
    seen = {}
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "api.deezer.com":
            return httpx.Response(200, json={"data": []})
        if req.url.path == "/database/search":
            seen["search_token"] = req.url.params.get("token")
            return httpx.Response(200, json={"results": [
                {"id": 42, "type": "release", "title": "Boygenius - The Record"}]})
        if req.url.path == "/releases/42":
            return httpx.Response(200, json={"title": "The Record", "artists": [{"name": "Boygenius"}],
                "images": [], "tracklist": [{"type_": "track", "title": "$20", "duration": "4:02"}]})
        raise AssertionError(req.url)
    enr = enrich_album("Boygenius", "The Record", client=_client(handler), discogs_token="TKN")
    assert enr is not None and enr.source == "discogs"
    assert seen["search_token"] == "TKN"


def test_discogs_works_without_token():
    seen = {}
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "api.deezer.com":
            return httpx.Response(200, json={"data": []})
        if req.url.path == "/database/search":
            seen["has_token"] = "token" in req.url.params
            return httpx.Response(200, json={"results": [
                {"id": 42, "type": "release", "title": "Boygenius - The Record"}]})
        if req.url.path == "/releases/42":
            return httpx.Response(200, json={"title": "The Record", "artists": [{"name": "Boygenius"}],
                "images": [], "tracklist": [{"type_": "track", "title": "$20", "duration": "4:02"}]})
        raise AssertionError(req.url)
    enr = enrich_album("Boygenius", "The Record", client=_client(handler))
    assert enr is not None and enr.source == "discogs"
    assert seen["has_token"] is False


from tastearr.clients.album_enrich import _matches


def test_matches_ignores_separators_and_punctuation():
    # "&" vs "," / "/", quotes, trailing period, "feat" — all should still match.
    assert _matches('Julianna Barwick & Mary Lattimore', 'Tragic Magic',
                    'Julianna Barwick, Mary Lattimore', 'Tragic Magic')
    assert _matches('Lee "Scratch" Perry & Mouse On Mars', 'Spatial, No Problem.',
                    'Lee Scratch Perry / Mouse On Mars', 'Spatial No Problem')
    assert _matches('A feat. B', 'X', 'A, B', 'X')
    # genuinely different artists still rejected
    assert not _matches('Boygenius', 'The Record', 'Someone Else', 'The Record')


def test_discogs_matches_when_artist_separator_differs():
    # Stored item uses "&"; the Discogs release credits the artists array (joined
    # with ", ") — must still match via the looser guard.
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "api.deezer.com":
            return httpx.Response(200, json={"data": []})
        if req.url.path == "/database/search":
            return httpx.Response(200, json={"results": [
                {"id": 7, "type": "release", "title": "Julianna Barwick & Mary Lattimore - Tragic Magic"}]})
        if req.url.path == "/releases/7":
            return httpx.Response(200, json={"title": "Tragic Magic",
                "artists": [{"name": "Julianna Barwick"}, {"name": "Mary Lattimore"}],
                "images": [], "tracklist": [{"type_": "track", "title": "Sugar Sludge", "duration": "5:00"}]})
        raise AssertionError(req.url)
    enr = enrich_album("Julianna Barwick & Mary Lattimore", "Tragic Magic",
                       client=_client(handler))
    assert enr is not None and enr.source == "discogs"
    assert enr.tracks[0].title == "Sugar Sludge"


def test_discogs_scans_past_a_wrong_first_release():
    # First release is a wrong edition credited to someone else; second matches.
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "api.deezer.com":
            return httpx.Response(200, json={"data": []})
        if req.url.path == "/database/search":
            return httpx.Response(200, json={"results": [
                {"id": 1, "type": "release", "title": "x"},
                {"id": 2, "type": "release", "title": "Boygenius - The Record"}]})
        if req.url.path == "/releases/1":
            return httpx.Response(200, json={"title": "Wrong Comp",
                "artists": [{"name": "Various"}], "images": [],
                "tracklist": [{"type_": "track", "title": "Nope", "duration": "1:00"}]})
        if req.url.path == "/releases/2":
            return httpx.Response(200, json={"title": "The Record",
                "artists": [{"name": "Boygenius"}], "images": [],
                "tracklist": [{"type_": "track", "title": "$20", "duration": "3:20"}]})
        raise AssertionError(req.url)
    enr = enrich_album("Boygenius", "The Record", client=_client(handler))
    assert enr is not None and enr.tracks[0].title == "$20"


from tastearr.clients.album_enrich import _strip_format


def test_strip_format_suffix():
    assert _strip_format("Fresia MagdalenaEP") == "Fresia Magdalena"   # glued badge
    assert _strip_format("Foo EP") == "Foo"
    assert _strip_format("Bar - Single") == "Bar"
    assert _strip_format("Baz LP") == "Baz"
    assert _strip_format("Sleep") == "Sleep"                            # not a badge
    assert _strip_format("Fresia Magdalena") == "Fresia Magdalena"


def test_matches_ignores_trailing_format_badge():
    assert _matches("Sofia Kourtesis", "Fresia MagdalenaEP",
                    "Sofia Kourtesis", "Fresia Magdalena")


def test_discogs_search_uses_cleaned_title_and_finds_release():
    seen = {}
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "api.deezer.com":
            return httpx.Response(200, json={"data": []})
        if req.url.path == "/database/search":
            seen.setdefault("release_title", req.url.params.get("release_title"))
            if req.url.params.get("type") == "release":
                return httpx.Response(200, json={"results": [
                    {"id": 9, "type": "release", "title": "Sofia Kourtesis - Fresia Magdalena"}]})
            return httpx.Response(200, json={"results": []})
        if req.url.path == "/releases/9":
            return httpx.Response(200, json={"title": "Fresia Magdalena",
                "artists": [{"name": "Sofia Kourtesis"}], "images": [{"uri": "http://d/c.jpg"}],
                "tracklist": [{"type_": "track", "title": "By Your Side", "duration": "4:00"}]})
        raise AssertionError(req.url)
    enr = enrich_album("Sofia Kourtesis", "Fresia MagdalenaEP", client=_client(handler))
    assert enr is not None and enr.source == "discogs"
    assert seen["release_title"] == "Fresia Magdalena"       # searched WITHOUT the glued EP
    assert enr.tracks[0].title == "By Your Side"


def test_discogs_falls_back_to_master_when_no_release_matches():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "api.deezer.com":
            return httpx.Response(200, json={"data": []})
        if req.url.path == "/database/search":
            if req.url.params.get("type") == "master":
                return httpx.Response(200, json={"results": [
                    {"id": 200, "type": "master", "title": "Sofia Kourtesis - Fresia Magdalena"}]})
            return httpx.Response(200, json={"results": []})    # no releases
        if req.url.path == "/masters/200":
            return httpx.Response(200, json={"title": "Fresia Magdalena",
                "artists": [{"name": "Sofia Kourtesis"}], "images": [{"uri": "http://d/m.jpg"}],
                "tracklist": [{"type_": "track", "title": "Habla Con Ella", "duration": "3:30"}]})
        raise AssertionError(req.url)
    enr = enrich_album("Sofia Kourtesis", "Fresia MagdalenaEP", client=_client(handler))
    assert enr is not None and enr.source == "discogs"
    assert enr.cover_url == "http://d/m.jpg"
    assert enr.tracks[0].title == "Habla Con Ella" and enr.tracks[0].length_ms == 210000


from tastearr.clients.album_enrich import _strip_paren, _subset_match


def test_strip_paren_disambiguator():
    assert _strip_paren("Navy Blue (5)") == "Navy Blue"
    assert _strip_paren("Boygenius") == "Boygenius"


def test_subset_match_tolerates_mangled_split():
    # scraper split the album's internal colon across artist+album; the hit's
    # clean artist+title tokens are all present in the scraped text.
    assert _subset_match("Navy Blue:Song of Sage", "Post Panic!/Navy's Reprise",
                         "Navy Blue", "Song of Sage: Post Panic!")
    # unrelated hit not a subset -> rejected
    assert not _subset_match("Navy Blue:Song of Sage", "Post Panic!",
                             "Some Other Artist", "Totally Different Album")


def test_discogs_combined_search_recovers_mangled_split():
    calls = []
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "api.deezer.com":
            return httpx.Response(200, json={"data": []})
        if req.url.path == "/database/search":
            calls.append(dict(req.url.params))
            # precise field searches (artist=/release_title=) find nothing;
            # only the combined free-text q= search returns the release.
            if req.url.params.get("q"):
                return httpx.Response(200, json={"results": [
                    {"id": 30, "type": "release", "title": "Navy Blue (5) - Song of Sage: Post Panic!"}]})
            return httpx.Response(200, json={"results": []})
        if req.url.path == "/releases/30":
            return httpx.Response(200, json={"title": "Song of Sage: Post Panic!",
                "artists": [{"name": "Navy Blue (5)"}], "images": [{"uri": "http://d/nb.jpg"}],
                "tracklist": [{"type_": "track", "title": "Navy's Reprise", "duration": "1:39"}]})
        raise AssertionError(req.url)
    enr = enrich_album("Navy Blue:Song of Sage", "Post Panic!/Navy's Reprise", client=_client(handler))
    assert enr is not None and enr.source == "discogs"
    assert enr.artist == "Navy Blue"                     # (5) disambiguator stripped
    assert enr.tracks[0].title == "Navy's Reprise"
    assert any("q" in c for c in calls)                  # combined search was used


def test_discogs_enrichment_exposes_ids():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "api.deezer.com":
            return httpx.Response(200, json={"data": []})
        if req.url.path == "/database/search":
            if req.url.params.get("type") == "release":
                return httpx.Response(200, json={"results": [
                    {"id": 42, "type": "release", "title": "Boygenius - The Record"}]})
            return httpx.Response(200, json={"results": []})
        if req.url.path == "/releases/42":
            return httpx.Response(200, json={"title": "The Record", "master_id": 777,
                "artists": [{"name": "Boygenius"}], "images": [],
                "tracklist": [{"type_": "track", "title": "$20", "duration": "3:20"}]})
        raise AssertionError(req.url)
    enr = enrich_album("Boygenius", "The Record", client=_client(handler))
    assert enr.source == "discogs"
    assert enr.discogs_release_id == 42
    assert enr.discogs_master_id == 777


from tastearr.clients.album_enrich import _loose, _discogs_detail_to_enrichment, titles_agree


def test_loose_deletes_apostrophes_rather_than_spacing_them():
    # Providers store contractions with the apostrophe deleted ("God's" -> "gods"),
    # not spaced ("god s"). Spacing produces a junk "s" token that misses the index.
    assert _loose("God's Pee") == "gods pee"
    assert _loose("Don't Bend! Ascend!") == "dont bend ascend"
    assert _loose("Rock 'n' Roll") == "rock n roll"
    assert _loose("’Allelujah!") == "allelujah"          # curly apostrophe too


def test_discogs_guard_matches_on_anv_credited_name():
    # Scraper captured the release's credited-as name (ANV "God's Pee"); the detail's
    # canonical `name` is the real artist. Guard must accept a match on either.
    data = {"title": "'Allelujah! Don't Bend Ascend",
            "artists": [{"name": "Godspeed You Black Emperor!", "anv": "God's Pee"}],
            "images": [], "master_id": 480223,
            "tracklist": [{"type_": "track", "title": "Mladic", "duration": "19:59"}]}
    enr = _discogs_detail_to_enrichment(
        "God's Pee", "'Allelujah! Don't Bend! Ascend!", data,
        {"type": "release", "id": 3944171}, _subset_match)
    assert enr is not None
    assert enr.artist == "Godspeed You Black Emperor!"   # canonical name kept for MB seed
    assert enr.discogs_via_subset is True


def test_discogs_enrichment_recovers_gods_pee_via_qsearch_and_anv():
    # End-to-end: field search misses (as it does live), q-search finds the release,
    # and the ANV lets the subset guard confirm it.
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "api.deezer.com":
            return httpx.Response(200, json={"data": []})
        if req.url.path == "/database/search":
            if "q" in req.url.params:                    # Phase B free-text
                return httpx.Response(200, json={"results": [
                    {"id": 3944171, "type": "release", "title": "God's Pee - 'Allelujah"}]})
            return httpx.Response(200, json={"results": []})  # Phase A field search misses
        if req.url.path == "/releases/3944171":
            return httpx.Response(200, json={
                "title": "'Allelujah! Don't Bend Ascend", "master_id": 480223,
                "artists": [{"name": "Godspeed You Black Emperor!", "anv": "God's Pee"}],
                "images": [], "tracklist": [
                    {"type_": "track", "title": "Mladic", "duration": "19:59"}]})
        raise AssertionError(req.url)
    enr = enrich_album("God's Pee", "'Allelujah! Don't Bend! Ascend!", client=_client(handler))
    assert enr is not None and enr.source == "discogs"
    assert enr.discogs_release_id == 3944171
    assert enr.discogs_via_subset is True


def test_titles_agree_loose_and_subset():
    assert titles_agree("'Allelujah! Don't Bend! Ascend!", "'Allelujah! Don't Bend Ascend")
    assert titles_agree("The Record", "The Record (Deluxe Edition)")   # edition stripped
    assert titles_agree("Mladic", "Mladic EP")                          # format badge
    assert not titles_agree("The Record", "Nowhere Else")


from tastearr.clients.album_enrich import discogs_lookup


def test_discogs_lookup_returns_top_master_url_from_raw_query():
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.host == "api.discogs.com" and req.url.path == "/database/search"
        assert req.url.params.get("q") == "God's Pee 'Allelujah! Don't Bend! Ascend!"  # raw, unsplit
        return httpx.Response(200, json={"results": [
            {"type": "master", "id": 480223, "title": "God's Pee* - 'Allelujah! Don't Bend Ascend"},
            {"type": "release", "id": 3944171, "title": "God's Pee* - 'Allelujah! Don't Bend Ascend"}]})
    hit = discogs_lookup("God's Pee", "'Allelujah! Don't Bend! Ascend!", client=_client(handler))
    assert hit is not None
    assert hit.kind == "master" and hit.id == 480223
    assert hit.url == "https://www.discogs.com/master/480223"
    assert hit.artist == "God's Pee"                       # ANV "*" stripped
    assert hit.album == "'Allelujah! Don't Bend Ascend"


def test_discogs_lookup_prefers_master_over_an_earlier_release():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [
            {"type": "release", "id": 1, "title": "Boygenius - The Record"},
            {"type": "master", "id": 2, "title": "Boygenius - The Record"}]})
    hit = discogs_lookup("Boygenius", "The Record", client=_client(handler))
    assert hit.kind == "master" and hit.id == 2


def test_discogs_lookup_falls_back_to_release_when_no_master():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [
            {"type": "release", "id": 7, "title": "Boygenius - The Record"}]})
    hit = discogs_lookup("Boygenius", "The Record", client=_client(handler))
    assert hit.kind == "release" and hit.id == 7
    assert hit.url == "https://www.discogs.com/release/7"


def test_discogs_lookup_rejects_implausible_top_hit():
    # Top hit unrelated to the query -> guarded out (no token overlap).
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [
            {"type": "master", "id": 9, "title": "Metallica - Master of Puppets"}]})
    assert discogs_lookup("Boygenius", "The Record", client=_client(handler)) is None


def test_discogs_lookup_none_on_error():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(500)
    assert discogs_lookup("X", "Y", client=_client(handler)) is None


def test_discogs_lookup_retries_cleaned_query_when_raw_misses():
    # Raw query carries scraper cruft ("[Live]", glued "EP", "OST") that Discogs'
    # search chokes on; a cleaned retry finds it.
    calls = []
    def handler(req: httpx.Request) -> httpx.Response:
        q = req.url.params.get("q")
        calls.append(q)
        if q == "British Sea Power From the Sea to the Land Beyond":   # cleaned
            return httpx.Response(200, json={"results": [
                {"type": "master", "id": 632196, "title": "British Sea Power - From The Sea To The Land Beyond"}]})
        return httpx.Response(200, json={"results": []})                # raw misses
    hit = discogs_lookup("British Sea Power", "From the Sea to the Land Beyond [OST]",
                         client=_client(handler))
    assert hit is not None and hit.id == 632196
    assert len(calls) == 2                                              # raw, then cleaned
    assert calls[0] == "British Sea Power From the Sea to the Land Beyond [OST]"


def test_discogs_lookup_cleaning_strips_glued_format_badge():
    def handler(req: httpx.Request) -> httpx.Response:
        q = req.url.params.get("q")
        if q == "Sofia Kourtesis Fresia Magdalena":
            return httpx.Response(200, json={"results": [
                {"type": "master", "id": 2036185, "title": "Sofia Kourtesis - Fresia Magdalena"}]})
        return httpx.Response(200, json={"results": []})
    hit = discogs_lookup("Sofia Kourtesis", "Fresia MagdalenaEP", client=_client(handler))
    assert hit is not None and hit.id == 2036185


def test_discogs_lookup_no_cleaned_retry_when_raw_hits():
    calls = []
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.params.get("q"))
        return httpx.Response(200, json={"results": [
            {"type": "master", "id": 2, "title": "Boygenius - The Record"}]})
    discogs_lookup("Boygenius", "The Record [EP]", client=_client(handler))
    assert len(calls) == 1                                              # raw hit -> no retry


def test_discogs_lookup_cleans_leading_paren_and_aka_artist():
    def handler(req: httpx.Request) -> httpx.Response:
        q = req.url.params.get("q")
        if q == "Alex G God Save the Animals":                 # leading "(Sandy) " stripped
            return httpx.Response(200, json={"results": [
                {"type": "master", "id": 111, "title": "(Sandy) Alex G - God Save The Animals"}]})
        if q == "J Dilla Jay Stay Paid":                       # "aka Jay Dee" dropped
            return httpx.Response(200, json={"results": [
                {"type": "master", "id": 222, "title": "J Dilla - Jay Stay Paid"}]})
        return httpx.Response(200, json={"results": []})
    h1 = discogs_lookup("(Sandy) Alex G", "God Save the Animals", client=_client(handler))
    assert h1 is not None and h1.id == 111
    h2 = discogs_lookup("J Dilla aka Jay Dee", "Jay Stay Paid", client=_client(handler))
    assert h2 is not None and h2.id == 222


from tastearr.clients.album_enrich import find_existing_mb
from tastearr.schemas import MBUrlMatch


def _fake_mb(match):
    return type("MB", (), {"find_by_url": lambda self, urls: match})()


def test_find_existing_mb_hit_when_url_linked_and_title_agrees():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [
            {"type": "master", "id": 42, "title": "Boygenius - The Record"}]})
    mb = _fake_mb(MBUrlMatch(mbid="rg-1", entity="release-group",
                             source_url="https://www.discogs.com/master/42",
                             mb_url="https://musicbrainz.org/release-group/rg-1",
                             title="The Record"))
    m = find_existing_mb(mb, "Boygenius", "The Record", client=_client(handler))
    assert m is not None and m.mbid == "rg-1"


def test_find_existing_mb_none_when_title_disagrees():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [
            {"type": "master", "id": 42, "title": "Boygenius - The Record"}]})
    mb = _fake_mb(MBUrlMatch(mbid="rg-x", entity="release-group", source_url="u",
                             mb_url="u", title="A Completely Different Album"))
    assert find_existing_mb(mb, "Boygenius", "The Record", client=_client(handler)) is None


def test_find_existing_mb_none_when_no_discogs_hit():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": []})
    mb = _fake_mb(MBUrlMatch(mbid="rg", entity="release-group", source_url="u", mb_url="u"))
    assert find_existing_mb(mb, "X", "Y", client=_client(handler)) is None


def test_deezer_album_id_returns_matching_hit_id():
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.host == "api.deezer.com" and req.url.path == "/search/album"
        return httpx.Response(200, json={"data": [
            {"id": 111, "title": "Wrong Album", "artist": {"name": "Nobody"}},
            {"id": 222, "title": "The Record", "artist": {"name": "Boygenius"}},
        ]})
    assert deezer_album_id("boygenius", "the record", client=_client(handler)) == 222


def test_deezer_album_id_returns_none_on_no_match():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [
            {"id": 111, "title": "Unrelated", "artist": {"name": "Nobody"}}]})
    assert deezer_album_id("boygenius", "the record", client=_client(handler)) is None


def test_deezer_album_id_swallows_errors_and_empty_input():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={})
    assert deezer_album_id("boygenius", "the record", client=_client(handler)) is None
    # empty artist/album short-circuits without any HTTP call
    assert deezer_album_id("", "the record") is None
    assert deezer_album_id("boygenius", "") is None
