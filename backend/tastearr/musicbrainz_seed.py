"""Build MusicBrainz release-editor seed data (seed-the-form).

MusicBrainz has no API to create artists or release-groups; new entities are
only made through the website's edit forms. The release editor is seeded by
POSTing form fields to it (a GET query string does NOT populate the form) — so
the frontend builds a hidden POST form from these fields and submits it in a new
tab. See https://musicbrainz.org/doc/Development/Seeding/Release_Editor
"""
from urllib.parse import urlencode

from tastearr.schemas import EnrichTrack

SEED_ACTION = "https://musicbrainz.org/release/add"


def build_release_seed_fields(
    artist_name: str,
    album_name: str,
    year: int | None,
    primary_type: str = "Album",
    sources: list[str] | None = None,
    tracks: list[EnrichTrack] | None = None,
) -> dict[str, str]:
    """The form fields to POST to the release editor to pre-fill it."""
    note = "Added via Tastearr"
    if sources:
        note += f" (sources: {', '.join(sources)})"
    fields: dict[str, str] = {
        "name": album_name,
        "artist_credit.names.0.name": artist_name,
        "artist_credit.names.0.artist.name": artist_name,
        "type": primary_type,
        "edit_note": note,
    }
    if year:
        fields["events.0.date.year"] = str(year)
    if tracks:
        by_disc: dict[int, list] = {}
        for t in tracks:
            by_disc.setdefault(t.disc or 1, []).append(t)
        for mi, disc in enumerate(sorted(by_disc)):
            fields[f"mediums.{mi}.format"] = "Digital Media"
            for ti, t in enumerate(by_disc[disc]):
                fields[f"mediums.{mi}.track.{ti}.name"] = t.title
                fields[f"mediums.{mi}.track.{ti}.number"] = str(t.position)
                if t.length_ms is not None:
                    fields[f"mediums.{mi}.track.{ti}.length"] = str(t.length_ms)
    return fields


def build_release_seed_url(
    artist_name: str,
    album_name: str,
    year: int | None,
    primary_type: str = "Album",
    sources: list[str] | None = None,
) -> str:
    """GET-URL form of the seed. Kept for reference/fallback; note the release
    editor only actually seeds from a POST, so the frontend submits the fields
    as a POST form rather than navigating to this URL."""
    fields = build_release_seed_fields(artist_name, album_name, year, primary_type, sources)
    return f"{SEED_ACTION}?{urlencode(list(fields.items()))}"
