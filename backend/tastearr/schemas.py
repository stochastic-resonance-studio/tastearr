from pydantic import BaseModel, Field, field_validator


class RawAlbum(BaseModel):
    source: str
    rank: int
    artist: str
    album: str
    score: float | None = None
    genres: list[str] = Field(default_factory=list)
    year: int = 0
    source_details: list[dict] = Field(default_factory=list)
    detail_url: str | None = None

    @field_validator("artist", "album")
    @classmethod
    def _collapse_ws(cls, v: str) -> str:
        # Scrapers occasionally emit doubled/edge whitespace; normalize it so it
        # never leaks into stored names or downstream matching.
        return " ".join(v.split())


class MBResolution(BaseModel):
    artist_mbid: str
    artist_name: str
    album_mbid: str
    confidence: str
    mb_score: int


class EnrichTrack(BaseModel):
    position: int
    title: str
    length_ms: int | None = None
    disc: int = 1


class Enrichment(BaseModel):
    source: str
    artist: str
    album: str
    cover_url: str | None = None
    tracks: list[EnrichTrack] = Field(default_factory=list)
    discogs_release_id: int | None = None
    discogs_master_id: int | None = None
    # True when the Discogs match came from the loose token-subset fallback
    # (mangled input). Such matches must NOT drive the silent MB auto-resolve.
    discogs_via_subset: bool = False


class DiscogsHit(BaseModel):
    kind: str          # "master" | "release"
    id: int
    url: str            # canonical https://www.discogs.com/{kind}/{id}
    artist: str         # parsed from the hit's "Artist - Album" title
    album: str


class MBUrlMatch(BaseModel):
    mbid: str
    entity: str        # "release-group" | "release"
    source_url: str    # the canonical external URL that matched
    mb_url: str         # https://musicbrainz.org/{entity}/{mbid}
    title: str = ""     # the MB record's title, for a loose confirm on loose matches
