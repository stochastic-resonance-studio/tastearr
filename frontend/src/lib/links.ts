export function listenLinks(artist: string, album: string) {
  const q = encodeURIComponent(`${artist} ${album}`);
  return {
    spotify: `https://open.spotify.com/search/${q}`,
    youtube: `https://www.youtube.com/results?search_query=${q}`,
    bandcamp: `https://bandcamp.com/search?q=${q}`,
  };
}
// Served by our backend cover proxy, which disk-caches Cover Art Archive images
// and negative-caches misses (see backend/tastearr/routers/cover.py).
export const coverArtUrl = (albumMbid: string) => `/api/cover/${albumMbid}`;
// The import-list feed Lidarr ingests (approved artists, banned filtered out).
// Served by backend/tastearr/routers/feed.py at /artists.json on the same host.
export const lidarrFeedUrl = () => `${window.location.origin}/artists.json`;
export const mbArtistUrl = (mbid: string) => `https://musicbrainz.org/artist/${mbid}`;
export const mbReleaseGroupUrl = (mbid: string) => `https://musicbrainz.org/release-group/${mbid}`;
