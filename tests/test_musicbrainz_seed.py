from urllib.parse import urlparse, parse_qs
from tastearr.musicbrainz_seed import (
    SEED_ACTION,
    build_release_seed_fields,
    build_release_seed_url,
)
from tastearr.schemas import EnrichTrack


def test_seed_fields_are_post_form_values():
    # The release editor only seeds from a POST form, so the fields dict (not the
    # GET URL) is what the client actually submits.
    fields = build_release_seed_fields("Boygenius", "The Record", 2023, sources=["aoty"])
    assert SEED_ACTION == "https://musicbrainz.org/release/add"
    assert fields["name"] == "The Record"
    assert fields["artist_credit.names.0.name"] == "Boygenius"
    assert fields["artist_credit.names.0.artist.name"] == "Boygenius"
    assert fields["events.0.date.year"] == "2023"
    assert fields["type"] == "Album"
    assert "aoty" in fields["edit_note"]


def test_seed_fields_omit_year_when_falsy():
    assert "events.0.date.year" not in build_release_seed_fields("X", "Y", None)
    assert "events.0.date.year" not in build_release_seed_fields("X", "Y", 0)


def test_seed_url_has_core_fields():
    url = build_release_seed_url("Boygenius", "The Record", 2023, sources=["aoty", "pitchfork"])
    parsed = urlparse(url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "musicbrainz.org"
    assert parsed.path == "/release/add"
    q = parse_qs(parsed.query)
    assert q["name"] == ["The Record"]
    assert q["artist_credit.names.0.name"] == ["Boygenius"]
    assert q["artist_credit.names.0.artist.name"] == ["Boygenius"]
    assert q["events.0.date.year"] == ["2023"]
    assert q["type"] == ["Album"]
    assert "aoty" in q["edit_note"][0] and "pitchfork" in q["edit_note"][0]


def test_seed_url_omits_year_when_none():
    url = build_release_seed_url("X", "Y", None)
    q = parse_qs(urlparse(url).query)
    assert "events.0.date.year" not in q


def test_seed_url_escapes_special_chars():
    url = build_release_seed_url("Sigur Rós", "( )", 2002)
    q = parse_qs(urlparse(url).query)
    assert q["artist_credit.names.0.name"] == ["Sigur Rós"]
    assert q["name"] == ["( )"]


def test_seed_fields_include_tracks_when_provided():
    fields = build_release_seed_fields(
        "Boygenius", "The Record", 2023,
        tracks=[EnrichTrack(position=1, title="Without You Without Them", length_ms=82000),
                EnrichTrack(position=2, title="$20", length_ms=None)])
    assert fields["mediums.0.format"] == "Digital Media"
    assert fields["mediums.0.track.0.name"] == "Without You Without Them"
    assert fields["mediums.0.track.0.number"] == "1"
    assert fields["mediums.0.track.0.length"] == "82000"
    assert fields["mediums.0.track.1.name"] == "$20"
    assert fields["mediums.0.track.1.number"] == "2"
    assert "mediums.0.track.1.length" not in fields   # None length omitted


def test_seed_fields_no_medium_keys_without_tracks():
    fields = build_release_seed_fields("X", "Y", 2000)
    assert not any(k.startswith("mediums.") for k in fields)


def test_seed_fields_group_multi_disc_into_separate_mediums():
    fields = build_release_seed_fields(
        "A", "B", 2020,
        tracks=[EnrichTrack(position=1, title="d1t1", length_ms=1000, disc=1),
                EnrichTrack(position=1, title="d2t1", length_ms=2000, disc=2)])
    assert fields["mediums.0.track.0.name"] == "d1t1"
    assert fields["mediums.1.track.0.name"] == "d2t1"
    assert fields["mediums.1.format"] == "Digital Media"
