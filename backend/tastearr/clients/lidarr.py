from datetime import datetime, timezone

import httpx
from pydantic import BaseModel, Field


class LidarrArtist(BaseModel):
    foreign_artist_id: str
    artist_name: str
    genres: list[str] = Field(default_factory=list)
    album_count: int = 0
    added: str | None = None


class LidarrClient:
    def __init__(self, base_url: str, api_key: str, client: httpx.Client):
        self._base = base_url.rstrip("/")
        self._headers = {"X-Api-Key": api_key}
        self._c = client

    def get_library(self) -> list[LidarrArtist]:
        r = self._c.get(f"{self._base}/api/v1/artist", headers=self._headers, timeout=60)
        r.raise_for_status()
        return [LidarrArtist(foreign_artist_id=a.get("foreignArtistId", ""),
                             artist_name=a.get("artistName", ""),
                             genres=a.get("genres", []) or [],
                             album_count=(a.get("statistics") or {}).get("albumCount", 0) or 0,
                             added=a.get("added")) for a in r.json()]

    def get_album_years(self) -> list[int]:
        """Release years across the library's albums (for the taste era chart).
        Skips albums with missing/unparseable dates, and drops implausible years
        (Lidarr uses a 0000 placeholder for unknown dates, which would otherwise
        render a bogus "0s" bucket on the era chart)."""
        r = self._c.get(f"{self._base}/api/v1/album", headers=self._headers, timeout=90)
        r.raise_for_status()
        max_year = datetime.now(timezone.utc).year + 1
        years: list[int] = []
        for a in r.json():
            rd = a.get("releaseDate")
            if rd and len(rd) >= 4 and rd[:4].isdigit():
                y = int(rd[:4])
                if 1900 <= y <= max_year:
                    years.append(y)
        return years

    def get_album_states(self) -> dict[str, str]:
        """Map MusicBrainz release-group id (Lidarr `foreignAlbumId`, == our
        Suggestion.album_mbid) -> "downloaded" (has track files / in library) or
        "wanted" (in Lidarr, monitored, no files yet). Albums Lidarr doesn't know
        are simply absent from the map. One call returns the whole album list."""
        r = self._c.get(f"{self._base}/api/v1/album", headers=self._headers, timeout=90)
        r.raise_for_status()
        states: dict[str, str] = {}
        for a in r.json():
            fid = a.get("foreignAlbumId")
            if not fid:
                continue
            files = (a.get("statistics") or {}).get("trackFileCount", 0) or 0
            states[fid] = "downloaded" if files > 0 else "wanted"
        return states

    def test_connection(self) -> bool:
        try:
            r = self._c.get(f"{self._base}/api/v1/system/status",
                            headers=self._headers, timeout=15)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    def create_import_list(self, name: str, base_url_feed: str, root_folder: str,
                           quality_profile_id: int, metadata_profile_id: int) -> dict:
        body = {"implementation": "CustomImport", "configContract": "CustomSettings",
                "fields": [{"name": "baseUrl", "value": base_url_feed}], "name": name,
                "rootFolderPath": root_folder, "qualityProfileId": quality_profile_id,
                "metadataProfileId": metadata_profile_id, "shouldMonitor": "none",
                "enableAutomaticAdd": True, "enabled": True, "tags": []}
        r = self._c.post(f"{self._base}/api/v1/importlist", headers=self._headers,
                         json=body, timeout=30)
        r.raise_for_status()
        return r.json()
