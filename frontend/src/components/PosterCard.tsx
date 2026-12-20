import { useEffect, useState } from "react";
import type { Suggestion } from "../types";
import { coverArtUrl } from "../lib/links";
import StatusBadge from "./primitives/StatusBadge";
import LidarrPill from "./primitives/LidarrPill";
import ScoreChip from "./primitives/ScoreChip";
import GenreChips from "./primitives/GenreChips";

function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "?";
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
  return (words[0][0] + words[1][0]).toUpperCase();
}

export default function PosterCard({
  row, matched, selected, isDetail, onToggle, onSelectDetail, onAction,
}: {
  row: Suggestion;
  matched: Set<string>;
  selected: boolean;
  isDetail: boolean;
  onToggle: (id: number) => void;
  onSelectDetail: (id: number) => void;
  onAction: (id: number, action: string) => void;
}) {
  const [artOk, setArtOk] = useState(true);

  useEffect(() => {
    setArtOk(true);
  }, [row.id]);

  const showArt = Boolean(row.album_mbid) && artOk;
  // When a card is actively selected for bulk action its controls stay pinned visible;
  // otherwise they only reveal on hover/keyboard-focus so the grid reads clean at rest.
  const reveal = selected ? "opacity-100" : "opacity-0 group-hover:opacity-100 focus-within:opacity-100";

  return (
    <div
      role="button"
      tabIndex={0}
      aria-label={`${row.artist_name} – ${row.album_name}`}
      onClick={() => onSelectDetail(row.id)}
      onKeyDown={(e) => {
        if (e.target !== e.currentTarget) return;
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelectDetail(row.id);
        }
      }}
      className={
        "group relative flex flex-col rounded-lg border bg-surface overflow-hidden cursor-pointer outline-hidden transition-all " +
        "focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg " +
        (selected
          ? "border-accent ring-2 ring-accent"
          : isDetail
            ? "border-accent/60 ring-1 ring-accent/40"
            : "border-border hover:border-fg-faint")
      }
    >
      <div className="relative aspect-square bg-surface-2">
        {showArt ? (
          <img
            src={coverArtUrl(row.album_mbid)}
            alt={`${row.album_name} cover art`}
            loading="lazy"
            onError={() => setArtOk(false)}
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center bg-surface-2">
            <span className="font-display text-3xl font-semibold text-fg-faint">
              {initials(row.artist_name)}
            </span>
          </div>
        )}

        <div className={"absolute left-2 top-2 z-10 transition-opacity " + reveal}>
          <input
            type="checkbox"
            aria-label={`select ${row.artist_name}`}
            checked={selected}
            onChange={() => onToggle(row.id)}
            onClick={(e) => e.stopPropagation()}
            className="h-4 w-4 rounded accent-accent outline-hidden
                       focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
          />
        </div>

        <div className="absolute right-2 top-2 rounded-md bg-surface/90 px-0.5 shadow-xs backdrop-blur-xs">
          <StatusBadge state={row.state} />
        </div>

        {row.lidarr_state && row.lidarr_state !== "absent" && (
          <div className="absolute left-2 top-2 rounded-md bg-surface/90 px-0.5 shadow-xs backdrop-blur-xs">
            <LidarrPill state={row.lidarr_state} />
          </div>
        )}

        <div className="absolute bottom-2 left-2 rounded-md bg-surface/90 px-1.5 py-0.5 shadow-xs backdrop-blur-xs">
          <ScoreChip score={row.score} />
        </div>

        <div
          className={"absolute inset-x-0 bottom-0 flex gap-1 bg-linear-to-t from-surface/95 to-transparent p-2 pt-6 transition-opacity " + reveal}
        >
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onAction(row.id, "approve");
            }}
            className="flex-1 rounded px-2 py-1 text-xs font-medium bg-status-approved/15 text-status-approved hover:bg-status-approved/25 transition-colors outline-hidden
                       focus-visible:ring-2 focus-visible:ring-accent"
          >
            Approve
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onAction(row.id, "ban");
            }}
            className="flex-1 rounded px-2 py-1 text-xs font-medium bg-status-banned/15 text-status-banned hover:bg-status-banned/25 transition-colors outline-hidden
                       focus-visible:ring-2 focus-visible:ring-accent"
          >
            Ban
          </button>
        </div>
      </div>

      <div className="space-y-1 p-2">
        <p className="truncate text-sm font-medium text-fg">{row.artist_name}</p>
        <p className="truncate text-xs text-fg-muted">{row.album_name}</p>
        {/* Full MB release date when a detail is warmed; bare year otherwise. */}
        <p className="text-xs tabular-nums text-fg-faint">{row.release_date || row.year}</p>
        <GenreChips genres={row.genres.slice(0, 2)} matched={matched} />
      </div>
    </div>
  );
}
