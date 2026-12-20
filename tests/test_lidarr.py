import json
import httpx
import respx
from pathlib import Path
from tastearr.clients.lidarr import LidarrClient

FIX = Path(__file__).parent / "fixtures"


@respx.mock
def test_get_library_maps_fields():
    respx.get("http://lidarr/api/v1/artist").mock(
        return_value=httpx.Response(200, json=json.loads((FIX / "lidarr_artists.json").read_text())))
    with httpx.Client() as c:
        lib = LidarrClient("http://lidarr", "key", c).get_library()
    assert lib[0].foreign_artist_id == "mbid-owned-1"
    assert lib[0].genres == ["Rock", "Indie"]


@respx.mock
def test_get_album_states_maps_downloaded_vs_wanted():
    albums = [
        {"foreignAlbumId": "rg-have", "statistics": {"trackFileCount": 10, "trackCount": 10}},
        {"foreignAlbumId": "rg-want", "statistics": {"trackFileCount": 0, "trackCount": 12}},
        {"foreignAlbumId": "rg-nostats"},            # missing statistics -> wanted
        {"statistics": {"trackFileCount": 5}},        # no foreignAlbumId -> skipped
    ]
    respx.get("http://lidarr/api/v1/album").mock(return_value=httpx.Response(200, json=albums))
    with httpx.Client() as c:
        states = LidarrClient("http://lidarr", "key", c).get_album_states()
    assert states == {"rg-have": "downloaded", "rg-want": "wanted", "rg-nostats": "wanted"}


@respx.mock
def test_test_connection():
    respx.get("http://lidarr/api/v1/system/status").mock(return_value=httpx.Response(200, json={}))
    with httpx.Client() as c:
        assert LidarrClient("http://lidarr", "key", c).test_connection() is True


@respx.mock
def test_get_library_parses_album_count_and_added():
    respx.get("http://lidarr/api/v1/artist").mock(return_value=httpx.Response(200, json=[
        {"foreignArtistId": "a1", "artistName": "Aphex Twin", "genres": ["Electronic"],
         "statistics": {"albumCount": 12}, "added": "2021-03-01T00:00:00Z"},
    ]))
    with httpx.Client() as c:
        lib = LidarrClient("http://lidarr", "key", c).get_library()
    assert lib[0].album_count == 12 and lib[0].added.startswith("2021-03-01")


@respx.mock
def test_get_album_years_parses_and_skips():
    respx.get("http://lidarr/api/v1/album").mock(return_value=httpx.Response(200, json=[
        {"releaseDate": "1997-09-23T00:00:00Z"},
        {"releaseDate": "2020-01-01"},
        {"releaseDate": None},
        {},
        {"releaseDate": "0000-01-01"},   # Lidarr placeholder for unknown date -> dropped
        {"releaseDate": "3999-01-01"},   # implausible far-future -> dropped
    ]))
    with httpx.Client() as c:
        years = LidarrClient("http://lidarr", "key", c).get_album_years()
    assert sorted(years) == [1997, 2020]   # only plausible years kept
