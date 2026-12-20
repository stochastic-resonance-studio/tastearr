from datetime import datetime, timezone
from sqlalchemy import Column, UniqueConstraint
from sqlalchemy.types import JSON
from sqlmodel import SQLModel, Field


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Suggestion(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    artist_mbid: str = Field(index=True)
    artist_name: str
    album_name: str
    year: int = Field(index=True)
    sources: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    rank: int = 9999
    score: float = 0.0
    confidence: str = "none"
    genres: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    genre_match_score: float = 0.0
    compatible: bool = False
    # Ownership vs. your Lidarr, matched by album_mbid -> Lidarr foreignAlbumId:
    # "absent" (unknown to Lidarr), "wanted" (monitored, no files), "downloaded"
    # (files present / in library). Recomputed each refresh.
    lidarr_state: str = Field(default="absent")
    state: str = Field(default="pending", index=True)
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)
    decided_at: datetime | None = None
    album_mbid: str = ""
    source_details: list[dict] = Field(default_factory=list, sa_column=Column(JSON))


class BannedArtist(SQLModel, table=True):
    artist_mbid: str = Field(primary_key=True)
    artist_name: str
    banned_at: datetime = Field(default_factory=_now)


class AppSetting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str


class MBCache(SQLModel, table=True):
    key: str = Field(primary_key=True)
    payload: str
    fetched_at: datetime = Field(default_factory=_now)


class AlbumDetail(SQLModel, table=True):
    album_mbid: str = Field(primary_key=True)
    artist_mbid: str = ""
    release_date: str | None = None
    tracklist: list[dict] = Field(default_factory=list, sa_column=Column(JSON))
    artist_area: str | None = None
    artist_tags: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    artist_links: list[dict] = Field(default_factory=list, sa_column=Column(JSON))
    # curated genres on the release-group; recovers a genre when the artist has
    # none. Merged into a suggestion's displayed genres.
    album_genres: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    deezer_album_id: int | None = None
    fetched_at: datetime = Field(default_factory=_now)


class GenrePreference(SQLModel, table=True):
    genre: str = Field(primary_key=True)   # casefolded + stripped
    tier: str                              # "love" | "block" (neutral rows are not stored)


class UnmatchedItem(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("artist_key", "album_key", name="uq_unmatched_keys"),)
    id: int | None = Field(default=None, primary_key=True)
    artist_key: str = Field(index=True)
    album_key: str = Field(index=True)
    artist_name: str
    album_name: str
    year: int | None = None
    sources: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    source_details: list[dict] = Field(default_factory=list, sa_column=Column(JSON))
    reason: str = "no_result"
    state: str = Field(default="pending", index=True)
    first_seen: datetime = Field(default_factory=_now)
    last_seen: datetime = Field(default_factory=_now)
    submitted_at: datetime | None = None
    resolved_mbid: str | None = None
    detail_url: str | None = None
