import { useMemo, useState } from "react";
import type { Suggestion } from "../types";
import StatusBadge from "./primitives/StatusBadge";
import LidarrPill from "./primitives/LidarrPill";
import ScoreChip from "./primitives/ScoreChip";
import GenreChips from "./primitives/GenreChips";

const ACTIONS = ["approve", "ban", "remove", "reset"] as const;

type SortKey = "score" | "release";
type SortDir = "asc" | "desc";

// The release date is a MusicBrainz first-release-date string ("2025-11-30",
// or a partial "2025" / "2025-03"); rows without a warmed detail fall back to
// the bare year so they still sort into the right neighbourhood.
const releaseText = (r: Suggestion): string => r.release_date || String(r.year ?? "");

const SORT_VALUE: Record<SortKey, (r: Suggestion) => number | string> = {
  score: (r) => r.score,
  release: releaseText,
};

function SortableHeader({
  label, sortKey, active, dir, onSort, className = "",
}: {
  label: string; sortKey: SortKey; active: boolean; dir: SortDir;
  onSort: (key: SortKey) => void; className?: string;
}) {
  return (
    <th className={`px-3 py-2 text-left ${className}`}
        aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : "none"}>
      <button
        type="button"
        onClick={() => onSort(sortKey)}
        className={"inline-flex items-center gap-1 rounded-sm text-xs font-medium uppercase tracking-wide transition-colors outline-hidden hover:text-fg " +
          "focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface " +
          (active ? "text-fg" : "text-fg-muted")}
      >
        {label}
        <span className={"text-[9px] leading-none " + (active ? "text-accent" : "text-transparent")}>
          {dir === "asc" ? "▲" : "▼"}
        </span>
      </button>
    </th>
  );
}

export default function DataTable({
  rows, matched, selected, onToggle, selectedDetailId, onSelectDetail, onAction,
}: {
  rows: Suggestion[];
  matched: Set<string>;
  selected: Set<number>;
  onToggle: (id: number) => void;
  selectedDetailId: number | null;
  onSelectDetail: (id: number) => void;
  onAction: (id: number, action: string) => void;
}) {
  const [sortKey, setSortKey] = useState<SortKey | null>(null);
  const [sortDir, setSortDir] = useState<SortDir>("desc");

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
  };

  const sortedRows = useMemo(() => {
    if (!sortKey) return rows;
    const value = SORT_VALUE[sortKey];
    const sign = sortDir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const va = value(a), vb = value(b);
      return (va < vb ? -1 : va > vb ? 1 : 0) * sign;
    });
  }, [rows, sortKey, sortDir]);

  return (
    <div className="overflow-auto rounded-sm border border-border">
      <table className="w-full text-sm border-collapse">
        <thead className="sticky top-0 z-10 bg-surface border-b border-border">
          <tr>
            <th className="w-8 px-3 py-2"></th>
            <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wide text-fg-muted">Artist</th>
            <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wide text-fg-muted">Album</th>
            <SortableHeader label="Released" sortKey="release" active={sortKey === "release"} dir={sortDir} onSort={handleSort} />
            <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wide text-fg-muted">Sources</th>
            <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wide text-fg-muted">Genres</th>
            <SortableHeader label="Score" sortKey="score" active={sortKey === "score"} dir={sortDir} onSort={handleSort} />
            <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wide text-fg-muted">Status</th>
            <th className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wide text-fg-muted">Actions</th>
          </tr>
        </thead>
        <tbody>
          {sortedRows.map((r) => (
            <tr
              key={r.id}
              tabIndex={0}
              aria-label={`${r.artist_name} – ${r.album_name}`}
              onClick={() => onSelectDetail(r.id)}
              onKeyDown={(e) => {
                if (e.target !== e.currentTarget) return;
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelectDetail(r.id);
                }
              }}
              className={"border-b border-border last:border-b-0 cursor-pointer outline-hidden transition-colors " +
                "focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-accent " +
                (selectedDetailId === r.id ? "bg-accent/5" : "hover:bg-surface-2")}
            >
              <td className="px-3 py-2" onClick={(e) => e.stopPropagation()}>
                <input
                  type="checkbox"
                  aria-label={`select ${r.artist_name}`}
                  checked={selected.has(r.id)}
                  onChange={() => onToggle(r.id)}
                  className="h-4 w-4 rounded accent-accent outline-hidden
                             focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
                />
              </td>
              <td className="px-3 py-2 font-medium text-fg">{r.artist_name}</td>
              <td className="px-3 py-2 text-fg">{r.album_name}</td>
              <td className="px-3 py-2 font-mono tabular-nums text-fg-muted whitespace-nowrap">{releaseText(r)}</td>
              <td className="px-3 py-2 text-fg-muted">{r.sources.join(", ")}</td>
              <td className="px-3 py-2 max-w-48">
                <GenreChips genres={r.genres} matched={matched} />
              </td>
              <td className="px-3 py-2">
                <ScoreChip score={r.score} />
              </td>
              <td className="px-3 py-2">
                <div className="flex items-center gap-1">
                  <StatusBadge state={r.state} />
                  <LidarrPill state={r.lidarr_state} />
                </div>
              </td>
              <td className="px-3 py-2 space-x-1" onClick={(e) => e.stopPropagation()}>
                {ACTIONS.map((a) => (
                  <button
                    key={a}
                    onClick={() => onAction(r.id, a)}
                    className="px-2 py-0.5 rounded text-xs capitalize bg-surface-2 text-fg-muted hover:bg-border hover:text-fg transition-colors outline-hidden
                               focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
                  >
                    {a}
                  </button>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
