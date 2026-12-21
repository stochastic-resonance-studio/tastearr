import { useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import type { Suggestion } from "../types";
import { getDetail } from "../api";
import { listenLinks, coverArtUrl, mbArtistUrl, mbReleaseGroupUrl } from "../lib/links";
import StatusBadge from "./primitives/StatusBadge";
import ScoreChip from "./primitives/ScoreChip";
import GenreChips from "./primitives/GenreChips";

const ACTIONS = ["approve", "ban", "remove", "reset"] as const;

const ACTION_STYLE: Record<(typeof ACTIONS)[number], string> = {
  approve: "bg-accent text-accent-fg hover:bg-accent/90",
  ban: "bg-status-banned/10 text-status-banned hover:bg-status-banned/20",
  remove: "bg-status-removed/10 text-status-removed hover:bg-status-removed/20",
  reset: "bg-surface-2 text-fg-muted hover:bg-border hover:text-fg",
};

const FOCUS_RING =
  "outline-hidden focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface";

const LISTEN_STYLE = {
  spotify: "bg-status-approved/10 text-status-approved hover:bg-status-approved/20",
  youtube: "bg-status-banned/10 text-status-banned hover:bg-status-banned/20",
  bandcamp: "bg-accent/10 text-accent hover:bg-accent/20",
  mb: "bg-surface-2 text-fg-muted hover:bg-border hover:text-fg",
};

function fmt(ms: number | null): string {
  if (!ms) return "";
  const s = Math.round(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="px-4 py-3 border-t border-border first:border-t-0">
      <h3 className="text-xs uppercase tracking-wide text-fg-muted mb-1.5">{title}</h3>
      {children}
    </div>
  );
}

export default function DetailDrawer({
  suggestion, matchedGenres, onAction, onClose,
}: {
  suggestion: Suggestion; matchedGenres: Set<string>;
  onAction: (id: number, action: string) => void; onClose: () => void;
}) {
  // Detail is a DB-only read (backend warms it in the background). While the
  // backend reports `warming` (a cold album whose warm is still in flight), poll
  // so an already-open drawer fills itself in place; stop once it lands.
  const { data } = useQuery({
    queryKey: ["detail", suggestion.id],
    queryFn: () => getDetail(suggestion.id),
    refetchInterval: (q) => (q.state.data?.warming ? 2500 : false),
  });
  const [artOk, setArtOk] = useState(true);
  const links = listenLinks(suggestion.artist_name, suggestion.album_name);

  useEffect(() => {
    setArtOk(true);
  }, [suggestion.id]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <>
      {/* Scrim: only shown as an overlay below the lg breakpoint, where the drawer floats above content. */}
      <div
        className="fixed inset-0 z-40 bg-bg/80 backdrop-blur-xs lg:hidden"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        className="fixed inset-y-0 right-0 z-50 w-full max-w-sm border-l border-border bg-surface
                   h-full overflow-auto flex flex-col
                   lg:static lg:z-auto lg:w-96 lg:max-w-none"
      >
        <div className="flex items-start justify-between gap-2 px-4 pt-4 pb-3">
          <div className="min-w-0">
            <h2 className="font-display text-lg font-semibold text-fg truncate">{suggestion.album_name}</h2>
            <p className="text-sm text-fg-muted truncate">{suggestion.artist_name}</p>
            <p className="text-xs text-fg-faint mt-0.5">{data?.release_date || suggestion.year}</p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <StatusBadge state={suggestion.state} />
            <button
              onClick={onClose}
              aria-label="close detail"
              className="rounded text-fg-faint hover:text-fg transition-colors text-lg leading-none px-1 outline-hidden
                         focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
            >
              ✕
            </button>
          </div>
        </div>

        <div className="px-4 pb-1">
          {suggestion.album_mbid && artOk ? (
            <img
              key={suggestion.album_mbid}
              src={coverArtUrl(suggestion.album_mbid)}
              alt=""
              loading="lazy"
              className="w-full aspect-square object-cover rounded-md bg-surface-2"
              onError={() => setArtOk(false)}
            />
          ) : (
            <div
              className="w-full aspect-square rounded-md bg-surface-2 flex items-center justify-center
                         font-display text-4xl font-semibold text-fg-faint select-none"
              aria-hidden="true"
            >
              {suggestion.artist_name.slice(0, 2).toUpperCase()}
            </div>
          )}
        </div>

        <Section title="Genres">
          <GenreChips genres={suggestion.genres} matched={matchedGenres} />
        </Section>

        <Section title="Sources">
          <table className="text-sm w-full">
            <tbody>
              {suggestion.source_details.map((d, i) => (
                <tr key={`${d.source}-${i}`}>
                  <td className="py-0.5 capitalize text-fg">{d.source}</td>
                  <td className="py-0.5 text-right text-fg-muted">#{d.rank}</td>
                  <td className="py-0.5 text-right"><ScoreChip score={d.score} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>

        {data && data.tracklist.length > 0 && (
          <Section title="Tracklist">
            <ol className="text-sm space-y-0.5">
              {data.tracklist.map((t, i) => (
                <li key={i} className="flex justify-between gap-2 text-fg">
                  <span className="truncate">{t.position ?? i + 1}. {t.title}</span>
                  <span className="font-mono tabular-nums text-fg-faint shrink-0">{fmt(t.length_ms)}</span>
                </li>
              ))}
            </ol>
          </Section>
        )}

        {data && (data.artist.area || data.artist.tags.length > 0 || data.artist.links.length > 0) && (
          <Section title="Artist">
            {data.artist.area && <p className="text-sm text-fg-muted">{data.artist.area}</p>}
            {data.artist.tags.length > 0 && (
              <p className="text-sm text-fg-faint">{data.artist.tags.join(" · ")}</p>
            )}
            {data.artist.links.length > 0 && (
              <div className="flex flex-wrap gap-x-3 gap-y-1 mt-1 text-sm">
                {data.artist.links.map((l) => (
                  <a key={l.url} href={l.url} target="_blank" rel="noreferrer"
                     className="rounded text-accent outline-hidden hover:underline
                                focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface">{l.label}</a>
                ))}
              </div>
            )}
          </Section>
        )}

        {data?.deezer_album_id != null && (
          <Section title="Player">
            <iframe
              title="Deezer player"
              src={`https://widget.deezer.com/widget/dark/album/${data.deezer_album_id}`}
              width="100%"
              height={152}
              frameBorder="0"
              allow="encrypted-media; clipboard-write"
              className="rounded-sm"
            />
          </Section>
        )}

        <Section title="Listen">
          <div className="flex flex-wrap gap-2 text-sm">
            <a href={links.spotify} target="_blank" rel="noreferrer"
               className={`px-2 py-1 rounded-sm transition-colors ${FOCUS_RING} ${LISTEN_STYLE.spotify}`}>Spotify</a>
            <a href={links.youtube} target="_blank" rel="noreferrer"
               className={`px-2 py-1 rounded-sm transition-colors ${FOCUS_RING} ${LISTEN_STYLE.youtube}`}>YouTube</a>
            <a href={links.bandcamp} target="_blank" rel="noreferrer"
               className={`px-2 py-1 rounded-sm transition-colors ${FOCUS_RING} ${LISTEN_STYLE.bandcamp}`}>Bandcamp</a>
            {suggestion.album_mbid && (
              <a href={mbReleaseGroupUrl(suggestion.album_mbid)} target="_blank" rel="noreferrer"
                 className={`px-2 py-1 rounded-sm transition-colors ${FOCUS_RING} ${LISTEN_STYLE.mb}`}>MusicBrainz</a>
            )}
            <a href={mbArtistUrl(suggestion.artist_mbid)} target="_blank" rel="noreferrer"
               className={`px-2 py-1 rounded-sm transition-colors ${FOCUS_RING} ${LISTEN_STYLE.mb}`}>Artist (MB)</a>
          </div>
        </Section>

        <div className="sticky bottom-0 mt-auto flex gap-1.5 px-4 py-3 border-t border-border bg-surface">
          {ACTIONS.map((a) => (
            <button key={a} onClick={() => onAction(suggestion.id, a)}
              className={`flex-1 px-2 py-1.5 rounded-sm text-sm font-medium capitalize transition-colors ${FOCUS_RING} ${ACTION_STYLE[a]}`}>
              {a}
            </button>
          ))}
        </div>
      </aside>
    </>
  );
}
