import type { Suggestion, Profile, Settings, RefreshStatus, SuggestionDetail, Stats, BackfillOverview, ActivityEvent, UpstreamHealth, UnmatchedItem, SeedForm, SourceInfo, GenreTier, GenreGroup } from "./types";

export class AuthError extends Error {
  constructor() {
    super("401");
    this.name = "AuthError";
  }
}

export const getAppPassword = (): string | null => localStorage.getItem("appPassword");
export const setAppPassword = (pw: string): void => localStorage.setItem("appPassword", pw);
export const clearAppPassword = (): void => localStorage.removeItem("appPassword");

function headers(): HeadersInit {
  const pw = getAppPassword();
  return { "Content-Type": "application/json", ...(pw ? { "X-App-Password": pw } : {}) };
}
async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, { ...init, headers: headers() });
  if (r.status === 401) throw new AuthError();
  if (!r.ok) throw new Error(`${r.status}`);
  return r.json() as Promise<T>;
}
export const apiGet = <T>(p: string) => req<T>(p);
export const apiPost = <T>(p: string, body?: unknown) =>
  req<T>(p, { method: "POST", body: body ? JSON.stringify(body) : undefined });
export const apiPut = <T>(p: string, body: unknown) =>
  req<T>(p, { method: "PUT", body: JSON.stringify(body) });

export const listSuggestions = (qs: string) => apiGet<Suggestion[]>(`/api/suggestions${qs}`);
export const getYears = (state: string) =>
  apiGet<number[]>(`/api/suggestions/years?state=${encodeURIComponent(state)}`);
export const getSuggestionSources = (state: string) =>
  apiGet<string[]>(`/api/suggestions/sources?state=${encodeURIComponent(state)}`);
export const getSuggestionGenres = (state: string) =>
  apiGet<GenreGroup[]>(`/api/suggestions/genres?state=${encodeURIComponent(state)}`);
export const getDetail = (id: number) => apiGet<SuggestionDetail>(`/api/suggestions/${id}/detail`);
export const act = (id: number, a: string) => apiPost(`/api/suggestions/${id}/${a}`);
export const bulk = (ids: number[], action: string) => apiPost(`/api/suggestions/bulk`, { ids, action });
export const getProfile = () => apiGet<Profile>("/api/profile");
export const setGenreTier = (genre: string, tier: GenreTier) =>
  apiPut<{ genre: string; tier: GenreTier }>("/api/genre-prefs", { genre, tier });
export const setMacroTier = (macro: string, tier: GenreTier) =>
  apiPut<{ macro: string; tier: GenreTier }>("/api/macro-prefs", { macro, tier });
export const rerankProfile = () => apiPost<{ rescored: number }>("/api/profile/rerank");
export const getSettings = () => apiGet<Settings>("/api/settings");
export const getSources = () => apiGet<SourceInfo[]>("/api/sources");
export const putSettings = (u: Settings) => apiPut<Settings>("/api/settings", u);
export const testConnection = (lidarr_url: string, lidarr_api_key: string) =>
  apiPost<{ ok: boolean }>("/api/settings/test-connection", { lidarr_url, lidarr_api_key });
export const refresh = () => apiPost<{ started: boolean }>("/api/refresh");
export const refreshStatus = () => apiGet<RefreshStatus>("/api/refresh/status");
export const getStats = () => apiGet<Stats>("/api/stats");
export const getBackfillOverview = () => apiGet<BackfillOverview>("/api/refresh/backfill/overview");
export const startDiscover = () => apiPost<{ started: boolean; reason?: string }>("/api/refresh/backfill/discover");
export const startBackfillYear = (year: number) =>
  apiPost<{ started: boolean; reason?: string }>(`/api/refresh/backfill/year/${year}`);
export const getActivity = (since: number) =>
  apiGet<{ events: ActivityEvent[]; max_seq: number }>(`/api/activity?since=${since}`);
export const getUpstreams = (force = false) =>
  apiGet<UpstreamHealth>(`/api/health/upstreams?force=${force ? 1 : 0}`);
export const warmDetails = (ids: number[]) =>
  apiPost<{ queued: number }>("/api/detail/warm", { ids });
// Missing items aren't on MusicBrainz, so year is the finest release signal they
// carry — order by it (newest first) rather than by when we last saw the row.
export const getMissing = (state = "pending", sort = "year") =>
  apiGet<UnmatchedItem[]>(
    `/api/missing?state=${encodeURIComponent(state)}&sort=${encodeURIComponent(sort)}`);
export const missingAction = (id: number, action: string) =>
  apiPost<{ ok: boolean; state: string }>(`/api/missing/${id}/${action}`);
export const getSeedForm = (id: number) =>
  apiGet<SeedForm>(`/api/missing/${id}/seed`);

export async function verifyAuth(): Promise<boolean> {
  try {
    await getSettings();
    return true;
  } catch (e) {
    if (e instanceof AuthError) return false;
    throw e;
  }
}
