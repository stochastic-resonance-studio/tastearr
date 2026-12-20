import json
from pathlib import Path

import httpx
import respx
from sqlmodel import Session, SQLModel, create_engine, select

from tastearr.clients.musicbrainz import MusicBrainzClient
from tastearr.models import MBCache
from tastearr.schemas import MBUrlMatch

FIX = Path(__file__).parent / "fixtures"


def _sess():
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    return Session(eng)


@respx.mock
def test_resolve_high_confidence_and_caches():
    route = respx.get(url__regex=r".*/release-group.*").mock(
        return_value=httpx.Response(200, json=json.loads((FIX / "mb_resolve.json").read_text())))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        res = mb.resolve("Artist One", "Album One")
        assert res.artist_mbid == "art-1" and res.confidence == "high" and res.mb_score == 100
        # second call served from cache — no new HTTP request
        mb.resolve("Artist One", "Album One")
    assert route.call_count == 1
    assert s.exec(select(MBCache)).first() is not None


@respx.mock
def test_resolve_fuzzy_when_names_differ_but_score_high():
    payload = {"release-groups": [{"id": "rg", "score": 80, "title": "Different",
        "artist-credit": [{"artist": {"id": "a", "name": "Other"}}]}]}
    respx.get(url__regex=r".*/release-group.*").mock(return_value=httpx.Response(200, json=payload))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.resolve("Artist One", "Album One").confidence == "fuzzy"


@respx.mock
def test_resolve_non_numeric_score_defaults_zero():
    payload = {"release-groups": [{"id": "rg", "score": "NA", "title": "Different",
        "artist-credit": [{"artist": {"id": "a", "name": "Other"}}]}]}
    respx.get(url__regex=r".*/release-group.*").mock(return_value=httpx.Response(200, json=payload))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        res = mb.resolve("Artist One", "Album One")
        assert res is not None
        assert res.mb_score == 0
        assert res.confidence == "none"


@respx.mock
def test_resolve_returns_none_when_no_results():
    respx.get(url__regex=r".*/release-group.*").mock(
        return_value=httpx.Response(200, json={"release-groups": []}))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.resolve("Artist One", "Album One") is None


@respx.mock
def test_get_json_retries_on_503_then_succeeds():
    payload = json.loads((FIX / "mb_resolve.json").read_text())
    route = respx.get(url__regex=r".*/release-group.*").mock(
        side_effect=[httpx.Response(503), httpx.Response(503), httpx.Response(200, json=payload)])
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        res = mb.resolve("Artist One", "Album One")
        assert res is not None and res.artist_mbid == "art-1"
    assert route.call_count == 3  # two 503s retried, third succeeds


@respx.mock
def test_get_json_retries_on_429():
    payload = json.loads((FIX / "mb_resolve.json").read_text())
    route = respx.get(url__regex=r".*/release-group.*").mock(
        side_effect=[httpx.Response(429), httpx.Response(200, json=payload)])
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.resolve("Artist One", "Album One") is not None
    assert route.call_count == 2


@respx.mock
def test_get_json_raises_after_retries_exhausted():
    route = respx.get(url__regex=r".*/release-group.*").mock(return_value=httpx.Response(503))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0, max_retries=2)
        try:
            mb.resolve("Artist One", "Album One")
            raised = False
        except httpx.HTTPStatusError:
            raised = True
    assert raised is True
    assert route.call_count == 3  # initial try + 2 retries, all 503


@respx.mock
def test_artist_genres():
    respx.get(url__regex=r".*/artist/art-1.*").mock(
        return_value=httpx.Response(200, json=json.loads((FIX / "mb_artist_genres.json").read_text())))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.artist_genres("art-1") == ["rock", "post-punk"]


@respx.mock
def test_artist_genres_falls_back_to_tags():
    respx.get(url__regex=r".*/artist/art-2.*").mock(
        return_value=httpx.Response(200, json={"genres": [], "tags": [{"name": "british"}]}))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.artist_genres("art-2") == ["british"]


@respx.mock
def test_release_group_detail_and_tracklist():
    rg = json.loads((FIX / "mb_release_group.json").read_text())
    rel = json.loads((FIX / "mb_release.json").read_text())
    respx.get(url__regex=r".*/release-group/rg-1.*").mock(return_value=httpx.Response(200, json=rg))
    respx.get(url__regex=r".*/release/rel-early.*").mock(return_value=httpx.Response(200, json=rel))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.release_group_detail("rg-1")["first-release-date"] == "2025-03-14"
        tl = mb.tracklist("rg-1")
        assert tl == [{"position": 1, "title": "Opener", "length_ms": 210000},
                      {"position": 2, "title": "Second", "length_ms": None}]


@respx.mock
def test_artist_detail_parses_area_tags_links():
    data = json.loads((FIX / "mb_artist_detail.json").read_text())
    respx.get(url__regex=r".*/artist/art-1.*").mock(return_value=httpx.Response(200, json=data))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        d = mb.artist_detail("art-1")
        assert d["area"] == "United States"
        assert d["tags"] == ["indie rock", "post-punk"]  # sorted by count desc
        assert {"label": "Wikipedia", "url": "https://en.wikipedia.org/wiki/Artist_One"} in d["links"]
        assert all(l["label"] != "" for l in d["links"])  # unknown relation types dropped


def test_detail_methods_empty_mbid_no_request():
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.release_group_detail("") == {}
        assert mb.tracklist("") == []
        assert mb.artist_detail("")["tags"] == []


@respx.mock
def test_resolve_matches_alias_via_credited_as_name():
    # Primary name is Japanese; the search hit credits the romanized moniker inline.
    payload = {"release-groups": [{"id": "rg-u", "score": 100, "title": "First Love",
        "artist-credit": [{"name": "Hikaru Utada",
            "artist": {"id": "utada", "name": "宇多田ヒカル", "sort-name": "Utada, Hikaru"}}]}]}
    respx.get(url__regex=r".*/release-group.*").mock(return_value=httpx.Response(200, json=payload))
    art = respx.get(url__regex=r".*/artist/utada.*").mock(return_value=httpx.Response(200, json={}))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        res = mb.resolve("Hikaru Utada", "First Love")
        assert res.confidence == "high"
        assert res.artist_mbid == "utada"
        assert res.artist_name == "宇多田ヒカル"        # canonical primary stored, not the moniker
    assert art.call_count == 0                          # inline match → no alias lookup


@respx.mock
def test_resolve_matches_via_sort_name():
    payload = {"release-groups": [{"id": "rg", "score": 100, "title": "First Love",
        "artist-credit": [{"name": "宇多田ヒカル",
            "artist": {"id": "utada", "name": "宇多田ヒカル", "sort-name": "Utada, Hikaru"}}]}]}
    respx.get(url__regex=r".*/release-group.*").mock(return_value=httpx.Response(200, json=payload))
    art = respx.get(url__regex=r".*/artist/utada.*").mock(return_value=httpx.Response(200, json={}))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.resolve("Utada, Hikaru", "First Love").confidence == "high"
    assert art.call_count == 0


@respx.mock
def test_resolve_matches_via_alias_lookup_when_inline_differs():
    # Inline names (Japanese primary + "Utada, Hikaru" sort) don't equal the query
    # moniker; score is high, so the alias endpoint is consulted and matches.
    payload = {"release-groups": [{"id": "rg", "score": 92, "title": "First Love",
        "artist-credit": [{"name": "宇多田ヒカル",
            "artist": {"id": "utada", "name": "宇多田ヒカル", "sort-name": "Utada, Hikaru"}}]}]}
    respx.get(url__regex=r".*/release-group.*").mock(return_value=httpx.Response(200, json=payload))
    aliases = {"name": "宇多田ヒカル", "sort-name": "Utada, Hikaru",
               "aliases": [{"name": "Hikaru Utada"}, {"name": "Utada"}]}
    art = respx.get(url__regex=r".*/artist/utada.*").mock(return_value=httpx.Response(200, json=aliases))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.resolve("Hikaru Utada", "First Love").confidence == "high"
    assert art.call_count == 1                          # alias lookup used


@respx.mock
def test_resolve_no_alias_lookup_below_threshold_stays_fuzzy():
    payload = {"release-groups": [{"id": "rg", "score": 80, "title": "First Love",
        "artist-credit": [{"name": "Someone", "artist": {"id": "x", "name": "Someone"}}]}]}
    respx.get(url__regex=r".*/release-group.*").mock(return_value=httpx.Response(200, json=payload))
    art = respx.get(url__regex=r".*/artist/x.*").mock(return_value=httpx.Response(200, json={}))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.resolve("Hikaru Utada", "First Love").confidence == "fuzzy"  # score 80 → fuzzy
    assert art.call_count == 0                          # below 85 → no alias lookup


@respx.mock
def test_artist_aliases_parses_names_and_aliases():
    aliases = {"name": "宇多田ヒカル", "sort-name": "Utada, Hikaru",
               "aliases": [{"name": "Hikaru Utada"}, {"name": "Utada"}]}
    respx.get(url__regex=r".*/artist/utada.*").mock(return_value=httpx.Response(200, json=aliases))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        got = mb.artist_aliases("utada")
    from tastearr.normalize import normalize_name
    assert normalize_name("Hikaru Utada") in got
    assert normalize_name("Utada, Hikaru") in got


def test_artist_aliases_empty_mbid_no_request():
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.artist_aliases("") == set()


@respx.mock
def test_find_by_url_single_shape_release_group():
    # bare single-resource shape
    payload = {"resource": "https://www.discogs.com/master/1",
               "relations": [{"target-type": "release_group", "ended": False,
                              "release-group": {"id": "rg-xyz", "title": "X"}}]}
    respx.get(url__regex=r".*/ws/2/url.*").mock(return_value=httpx.Response(200, json=payload))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        m = mb.find_by_url(["https://www.discogs.com/master/1"])
        assert isinstance(m, MBUrlMatch)
        assert m.mbid == "rg-xyz" and m.entity == "release-group"
        assert m.mb_url == "https://musicbrainz.org/release-group/rg-xyz"
        assert m.title == "X"     # MB record title carried through for a loose confirm


@respx.mock
def test_find_by_url_batch_shape_prefers_release_group():
    payload = {"urls": [
        {"resource": "https://www.discogs.com/release/2",
         "relations": [{"release": {"id": "rel-1", "title": "R"}}]},
        {"resource": "https://www.discogs.com/master/1",
         "relations": [{"release-group": {"id": "rg-1", "title": "RG"}}]},
    ]}
    respx.get(url__regex=r".*/ws/2/url.*").mock(return_value=httpx.Response(200, json=payload))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        m = mb.find_by_url(["https://www.discogs.com/release/2", "https://www.discogs.com/master/1"])
        assert m.entity == "release-group" and m.mbid == "rg-1"   # RG preferred over release


@respx.mock
def test_find_by_url_no_relations_returns_none():
    respx.get(url__regex=r".*/ws/2/url.*").mock(
        return_value=httpx.Response(200, json={"resource": "u", "relations": []}))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.find_by_url(["https://www.discogs.com/release/9"]) is None


@respx.mock
def test_find_by_url_404_returns_none():
    respx.get(url__regex=r".*/ws/2/url.*").mock(return_value=httpx.Response(404))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.find_by_url(["https://www.discogs.com/release/9"]) is None


def test_find_by_url_skips_uncanonicalizable_and_empty():
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        # all inputs non-canonicalizable -> no request, None
        assert mb.find_by_url(["https://example.com/x", ""]) is None


from tastearr.clients.musicbrainz import primary_artist
from tastearr.schemas import MBResolution


def test_primary_artist_takes_first_before_separator():
    assert primary_artist("Arooj Aftab / Vijay Iyer / Shahzad Ismaily") == "Arooj Aftab"
    assert primary_artist("A, B & C") == "A"
    assert primary_artist("Julianna Barwick feat. Mary Lattimore") == "Julianna Barwick"
    assert primary_artist("Boygenius") == "Boygenius"


def _mb_no_net():
    with httpx.Client() as c:
        return MusicBrainzClient(c, next(iter([_sess()])), "me@x.com", min_interval=0)


def test_resolve_best_tries_primary_artist_variant_and_prefers_high():
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        seen = []
        table = {
            "Arooj Aftab / Vijay Iyer / Shahzad Ismaily": None,
            "Arooj Aftab, Vijay Iyer & Shahzad Ismaily":
                MBResolution(artist_mbid="a", artist_name="Arooj Aftab", album_mbid="rg",
                             confidence="fuzzy", mb_score=100),
            "Arooj Aftab":
                MBResolution(artist_mbid="a", artist_name="Arooj Aftab", album_mbid="rg",
                             confidence="high", mb_score=100),
        }
        def fake_resolve(artist, album):
            seen.append(artist)
            return table.get(artist)
        mb.resolve = fake_resolve
        res = mb.resolve_best("Arooj Aftab / Vijay Iyer / Shahzad Ismaily", "Love in Exile",
                              extra_artists=["Arooj Aftab, Vijay Iyer & Shahzad Ismaily"])
        assert res is not None and res.confidence == "high" and res.album_mbid == "rg"
        assert "Arooj Aftab" in seen   # primary-artist variant was tried


def test_resolve_best_returns_none_when_all_variants_miss_or_weak():
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        mb.resolve = lambda artist, album: (
            MBResolution(artist_mbid="", artist_name="", album_mbid="x",
                         confidence="none", mb_score=10))
        assert mb.resolve_best("X", "Y") is None


@respx.mock
def test_resolve_falls_back_to_free_text_when_field_query_empty():
    # MB stores "Chloe × Halle" (U+00D7); the quoted artist:"Chloe x Halle" phrase
    # returns nothing, but a free-text query finds the release-group. resolve() must
    # retry free-text and, with the ×->x fold, land a high-confidence match.
    hit = {"release-groups": [{"id": "rg-uh", "score": 100, "title": "Ungodly Hour",
        "artist-credit": [{"artist": {"id": "ch", "name": "Chloe × Halle",
                                      "sort-name": "Chloe × Halle"}}]}]}
    route = respx.get(url__regex=r".*/release-group.*").mock(side_effect=[
        httpx.Response(200, json={"release-groups": []}),   # field query misses
        httpx.Response(200, json=hit),                      # free-text query hits
    ])
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        res = mb.resolve("Chloe x Halle", "Ungodly Hour")
        assert res is not None
        assert res.confidence == "high" and res.album_mbid == "rg-uh"
    assert route.call_count == 2   # field query + free-text fallback


@respx.mock
def test_resolve_no_free_text_call_when_field_query_hits():
    route = respx.get(url__regex=r".*/release-group.*").mock(
        return_value=httpx.Response(200, json=json.loads((FIX / "mb_resolve.json").read_text())))
    with httpx.Client() as c, _sess() as s:
        mb = MusicBrainzClient(c, s, "me@x.com", min_interval=0)
        assert mb.resolve("Artist One", "Album One").confidence == "high"
    assert route.call_count == 1   # field query hit -> no fallback
