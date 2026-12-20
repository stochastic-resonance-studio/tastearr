import GenreMultiSelect from "./GenreMultiSelect";
import type { GenreGroup } from "../types";

export interface Filters {
  source: string;
  year: string;
  confidence: string;
  compatible: string;
  lidarr_view: string; // "" = hide downloaded (default) | "hide_owned" | "show_all"
  genres: string;
  macros: string;
  sort: string;
}

const CONFIDENCES = ["high", "fuzzy", "none"];
const LIDARR_VIEWS: { value: string; label: string }[] = [
  { value: "", label: "Hide downloaded" },
  { value: "hide_owned", label: "Hide anything in Lidarr" },
  { value: "show_all", label: "Show all (incl. library)" },
];
const SORTS: { value: string; label: string }[] = [
  { value: "created", label: "Sort: Recently added" },
  { value: "release", label: "Sort: Release date" },
  { value: "match", label: "Sort: Match" },
  { value: "rank", label: "Sort: Rank" },
  { value: "year", label: "Sort: Year" },
];

const selectCls =
  "bg-surface border border-border rounded-md px-2 py-1.5 text-sm text-fg " +
  "hover:border-fg-faint focus:outline-hidden focus:ring-2 focus:ring-accent/50 focus:border-accent " +
  "transition-colors cursor-pointer";

export default function FilterBar({
  value,
  onChange,
  search,
  onSearch,
  years = [],
  sources = [],
  genreGroups = [],
}: {
  value: Filters;
  onChange: (v: Filters) => void;
  search: string;
  onSearch: (s: string) => void;
  years?: number[];
  sources?: string[];
  genreGroups?: GenreGroup[];
}) {
  const set = (k: keyof Filters) => (e: React.ChangeEvent<HTMLSelectElement>) =>
    onChange({ ...value, [k]: e.target.value });

  // Keep the active source selectable even if it's no longer among the results
  // (e.g. a source disabled after a scan) so the filter never silently drops it.
  const sourceOptions =
    value.source && !sources.includes(value.source)
      ? [value.source, ...sources]
      : sources;

  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="relative">
        <svg
          aria-hidden="true"
          viewBox="0 0 20 20"
          className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-fg-faint"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.75}
        >
          <circle cx="8.5" cy="8.5" r="5.5" />
          <path d="M17 17l-4-4" strokeLinecap="round" />
        </svg>
        <input
          value={search}
          onChange={(e) => onSearch(e.target.value)}
          placeholder="Search…"
          aria-label="Search suggestions"
          className="w-48 rounded-md border border-border bg-surface py-1.5 pl-7 pr-2 text-sm text-fg
                     placeholder:text-fg-faint hover:border-fg-faint focus:outline-hidden focus:ring-2
                     focus:ring-accent/50 focus:border-accent transition-colors"
        />
      </div>

      <div className="h-4 w-px bg-border mx-0.5" aria-hidden="true" />

      <select
        value={value.source}
        onChange={set("source")}
        aria-label="Filter by source"
        className={selectCls}
      >
        <option value="">All sources</option>
        {sourceOptions.map((s) => (
          <option key={s} value={s} className="capitalize">
            {s}
          </option>
        ))}
      </select>

      <GenreMultiSelect
        macros={value.macros}
        genres={value.genres}
        groups={genreGroups}
        onChange={(v) => onChange({ ...value, macros: v.macros, genres: v.genres })}
      />

      {years.length > 0 && (
        <select
          value={value.year}
          onChange={set("year")}
          aria-label="Filter by year"
          className={`${selectCls} font-mono tabular-nums`}
        >
          <option value="">All years</option>
          {years.map((y) => (
            <option key={y} value={String(y)}>
              {y}
            </option>
          ))}
        </select>
      )}

      <select
        value={value.confidence}
        onChange={set("confidence")}
        aria-label="Filter by confidence"
        className={selectCls}
      >
        <option value="">Any confidence</option>
        {CONFIDENCES.map((c) => (
          <option key={c} value={c} className="capitalize">
            {c}
          </option>
        ))}
      </select>

      <select
        value={value.compatible}
        onChange={set("compatible")}
        aria-label="Filter by compatibility"
        className={selectCls}
      >
        <option value="">Any compatibility</option>
        <option value="true">Compatible</option>
        <option value="false">Incompatible</option>
      </select>

      <select
        value={value.lidarr_view}
        onChange={set("lidarr_view")}
        aria-label="Filter by Lidarr ownership"
        className={selectCls}
      >
        {LIDARR_VIEWS.map((v) => (
          <option key={v.value} value={v.value}>{v.label}</option>
        ))}
      </select>

      <select
        value={value.sort}
        onChange={set("sort")}
        aria-label="Sort by"
        className={`${selectCls} ml-auto`}
      >
        {SORTS.map((s) => (
          <option key={s.value} value={s.value}>
            {s.label}
          </option>
        ))}
      </select>
    </div>
  );
}
