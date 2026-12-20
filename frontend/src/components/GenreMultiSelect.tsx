import { useState, useRef, useEffect } from "react";
import type { GenreGroup } from "../types";

function parse(v: string): string[] {
  return v.split(",").map((s) => s.trim()).filter(Boolean);
}

const triggerCls =
  "bg-surface border border-border rounded-md px-2 py-1.5 text-sm text-fg " +
  "hover:border-fg-faint focus:outline-hidden focus:ring-2 focus:ring-accent/50 focus:border-accent " +
  "transition-colors cursor-pointer";

export default function GenreMultiSelect({
  macros, genres, groups, onChange,
}: {
  macros: string; genres: string; groups: GenreGroup[];
  onChange: (v: { macros: string; genres: string }) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const ref = useRef<HTMLDivElement>(null);
  const selMacros = parse(macros);
  const selGenres = parse(genres);
  const count = selMacros.length + selGenres.length;

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const macroOrder = groups.map((g) => g.macro);
  const genreOrder = groups.flatMap((g) => g.genres);
  const orderBy = (order: string[], next: string[]) =>
    [...order.filter((o) => next.includes(o)), ...next.filter((n) => !order.includes(n))].join(",");

  const toggleMacro = (m: string, on: boolean) =>
    onChange({ macros: orderBy(macroOrder, on ? [...selMacros, m] : selMacros.filter((x) => x !== m)), genres });
  const toggleGenre = (g: string, on: boolean) =>
    onChange({ macros, genres: orderBy(genreOrder, on ? [...selGenres, g] : selGenres.filter((x) => x !== g)) });
  const toggleExpand = (m: string) =>
    setExpanded((prev) => { const n = new Set(prev); n.has(m) ? n.delete(m) : n.add(m); return n; });

  const q = query.trim().toLowerCase();
  const view = groups
    .map((g) => ({
      macro: g.macro,
      total: g.genres.length,
      nameMatch: g.macro.toLowerCase().includes(q),
      kids: q ? g.genres.filter((x) => x.toLowerCase().includes(q)) : g.genres,
    }))
    .filter((g) => !q || g.nameMatch || g.kids.length > 0);

  return (
    <div className="relative" ref={ref}>
      <button type="button" onClick={() => setOpen((o) => !o)} className={triggerCls}
        aria-label={`Filter by genres${count ? ` · ${count}` : ""}`} aria-expanded={open}>
        Genres{count ? ` · ${count}` : ""}
      </button>

      {open && (
        <div className="absolute z-20 mt-1 w-72 rounded-md border border-border bg-surface p-2 shadow-lg">
          <input value={query} onChange={(e) => setQuery(e.target.value)}
            placeholder="Search genres…" aria-label="Search genres"
            className="mb-2 w-full rounded border border-border bg-surface px-2 py-1 text-sm text-fg
                       placeholder:text-fg-faint focus:outline-hidden focus:ring-2 focus:ring-accent/50" />

          {count > 0 && (
            <div className="mb-2 flex flex-wrap gap-1">
              {selMacros.map((m) => (
                <span key={`m-${m}`} className="inline-flex items-center gap-1 rounded-sm bg-accent/15 px-1.5 py-0.5 text-xs text-accent">
                  {m}
                  <button type="button" aria-label={`remove ${m}`} onClick={() => toggleMacro(m, false)}
                    className="hover:text-fg">×</button>
                </span>
              ))}
              {selGenres.map((g) => (
                <span key={`g-${g}`} className="inline-flex items-center gap-1 rounded-sm bg-surface-2 px-1.5 py-0.5 text-xs text-fg">
                  {g}
                  <button type="button" aria-label={`remove ${g}`} onClick={() => toggleGenre(g, false)}
                    className="text-fg-faint hover:text-fg">×</button>
                </span>
              ))}
              <button type="button" onClick={() => onChange({ macros: "", genres: "" })}
                className="text-xs text-fg-muted hover:text-fg">Clear</button>
            </div>
          )}

          <div className="max-h-64 space-y-0.5 overflow-auto">
            {view.length === 0 && <p className="px-1 py-2 text-xs text-fg-faint">No genres</p>}
            {view.map((g) => {
              const showKids = q ? true : expanded.has(g.macro);
              return (
                <div key={g.macro}>
                  <div className="flex items-center gap-2 px-1 py-0.5 text-sm">
                    <input type="checkbox" aria-label={`all ${g.macro}`}
                      checked={selMacros.includes(g.macro)}
                      onChange={(e) => toggleMacro(g.macro, e.target.checked)}
                      className="h-4 w-4 rounded border-border accent-accent outline-hidden
                                 focus-visible:ring-2 focus-visible:ring-accent" />
                    <button type="button" aria-label={`toggle ${g.macro}`} aria-expanded={showKids}
                      onClick={() => toggleExpand(g.macro)}
                      className="flex-1 text-left font-medium text-fg">
                      {g.macro} <span className="text-xs text-fg-faint">· {g.total}</span>
                    </button>
                  </div>
                  {showKids && (
                    <div className="ml-5 space-y-0.5">
                      {g.kids.map((k) => (
                        <label key={k} className="flex items-center gap-2 px-1 py-0.5 text-sm text-fg">
                          <input type="checkbox" aria-label={k} checked={selGenres.includes(k)}
                            onChange={(e) => toggleGenre(k, e.target.checked)}
                            className="h-4 w-4 rounded border-border accent-accent outline-hidden
                                       focus-visible:ring-2 focus-visible:ring-accent" />
                          <span className="truncate">{k}</span>
                        </label>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
