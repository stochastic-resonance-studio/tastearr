export interface Suggestion {
  id: number; artist_mbid: string; artist_name: string; album_name: string;
  year: number; sources: string[]; rank: number; score: number; confidence: string;
  genres: string[]; genre_match_score: number; compatible: boolean; state: string;
  album_mbid: string;
  release_date: string | null;
  lidarr_state?: string; // "absent" | "wanted" | "downloaded"
  source_details: { source: string; rank: number; score: number | null }[];
}
export type GenreTier = "love" | "neutral" | "block";
export interface TasteGenre { genre: string; weight: number; share: number; tier: GenreTier; }
export interface TasteGenreChild { genre: string; weight: number; share: number; tier: GenreTier; explicit: boolean }
export interface TasteMacroGroup { macro: string; weight: number; share: number; tier: GenreTier; genres: TasteGenreChild[] }
export interface Profile {
  total_artists: number;
  total_albums: number;
  total_genres: number;
  top_genres: TasteGenre[];
  macro_groups: TasteMacroGroup[];
  top_artists: { name: string; album_count: number }[];
  eras: { decade: number; count: number }[];
  summary: { headline: string; eclecticness: number; label: string };
  loved: { genre: string; weight: number }[];
  blocked: { genre: string; weight: number }[];
  recent: { name: string; added: string | null }[];
}
export type Settings = Record<string, string>;
export interface RefreshProgress {
  phase?: string; source?: string | null;
  scraped?: number; resolve_done?: number; resolve_total?: number;
  upserted?: number; parked?: number; failed?: number;
}
export interface RefreshStatus {
  running: boolean; last_result: Record<string, unknown> | null; last_error: string | null;
  progress?: RefreshProgress | null;
}
export interface Stats { pending: number; approved: number; banned: number; removed: number; unmatched: number }
export interface SuggestionDetail {
  artist_mbid: string;
  album_mbid: string;
  release_date: string | null;
  tracklist: { position: number | null; title: string; length_ms: number | null }[];
  artist: { area: string | null; tags: string[]; links: { label: string; url: string }[] };
  warming: boolean;
  deezer_album_id?: number | null;
}
export interface BackfillJob {
  running: boolean;
  status: string;
  current_year: number | null;
  years_total: number;
  years_done: number;
  result: Record<string, unknown> | null;
  error: string | null;
}
export interface BackfillYear { year: number; count: number; }
export interface BackfillOverview {
  discovered: boolean;
  floors: Record<string, number> | null;
  years: BackfillYear[];
  job: BackfillJob;
}
export interface ActivityEvent { seq: number; ts: string; level: string; logger: string; message: string; }
export interface UpstreamCheck { ok: boolean; latency_ms: number; detail: string; }
export interface UpstreamHealth { checked_at: string; upstreams: Record<string, UpstreamCheck>; }
export interface UnmatchedItem {
  id: number; artist_key: string; album_key: string; artist_name: string; album_name: string;
  year: number | null; sources: string[];
  source_details: { source: string; rank: number; score: number | null }[];
  reason: "no_result" | "low_confidence"; state: string;
  first_seen: string; last_seen: string; submitted_at: string | null; resolved_mbid: string | null;
}
export interface EnrichTrack { position: number; title: string; length_ms: number | null; }
export interface Enrichment {
  matched: boolean; source: string | null; artist: string | null; album: string | null;
  cover_url: string | null; tracks: EnrichTrack[];
}
export interface ExistingMb { mbid: string; entity: string; url: string; }
export interface PossibleMb { mbid: string; entity: string; url: string; artist_name: string; confidence: string; }
export interface SeedForm { action: string; fields: Record<string, string>; enrichment: Enrichment; existing_mb: ExistingMb | null; possible_mb: PossibleMb | null; url: string; }
export type SourceInfo = { name: string; label: string; needs_flaresolverr: boolean };
export interface GenreGroup { macro: string; genres: string[] }
