import { useState, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { listSuggestions, act, bulk, getProfile, getYears, getSuggestionSources, getSuggestionGenres, getDetail, warmDetails } from "../api";
import type { Suggestion } from "../types";
import TopBar from "../components/TopBar";
import FilterBar, { Filters } from "../components/FilterBar";
import DataTable from "../components/DataTable";
import PosterGrid from "../components/PosterGrid";
import BulkBar from "../components/BulkBar";
import DetailDrawer from "../components/DetailDrawer";

const VIEW_KEY = "tastearr.view";

const SECTION_LABEL: Record<string, string> = {
  pending: "new",
  approved: "approved",
  banned: "banned",
  removed: "removed",
};

export default function SuggestionsView({ state, title }: { state: string; title: string }) {
  const qc = useQueryClient();
  const [filters, setFilters] = useState<Filters>({ source: "", year: state === "pending" ? String(new Date().getFullYear()) : "", confidence: "", compatible: "", lidarr_view: "", genres: "", macros: "", sort: "release" });
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [view, setView] = useState<"grid" | "table">(
    () => (localStorage.getItem(VIEW_KEY) as "grid" | "table") || "grid"
  );
  const [params, setParams] = useSearchParams();
  const sel = params.get("sel");

  // Every filter (including year) goes to the server query; search stays client-side.
  const qs =
    "?" +
    Object.entries({ state, ...filters })
      .filter(([, v]) => v !== "")
      .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
      .join("&");

  const { data: rows = [] } = useQuery({
    queryKey: ["sugg", state, qs],
    queryFn: () => listSuggestions(qs),
  });
  const rowIds = rows.map((r: Suggestion) => r.id).join(",");
  useEffect(() => {
    if (!rows.length) return;
    const ids = rows.map((r: Suggestion) => r.id);
    warmDetails(ids).catch(() => {});
    ids.forEach((id) =>
      qc.prefetchQuery({ queryKey: ["detail", id], queryFn: () => getDetail(id) })
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rowIds]);
  const { data: profile } = useQuery({ queryKey: ["profile"], queryFn: getProfile });
  const matched = new Set((profile?.top_genres ?? []).map((g) => g.genre));

  const { data: years = [] } = useQuery({
    queryKey: ["years", state],
    queryFn: () => getYears(state),
  });

  const { data: sourceOptions = [] } = useQuery({
    queryKey: ["suggestionSources", state],
    queryFn: () => getSuggestionSources(state),
  });

  const { data: genreOptions = [] } = useQuery({
    queryKey: ["suggestionGenres", state],
    queryFn: () => getSuggestionGenres(state),
  });

  const shown = rows.filter((r: Suggestion) => {
    const q = search.trim().toLowerCase();
    return !q || r.artist_name.toLowerCase().includes(q) || r.album_name.toLowerCase().includes(q);
  });

  const inval = () => {
    qc.invalidateQueries({ queryKey: ["sugg"] });
    qc.invalidateQueries({ queryKey: ["stats"] });
  };
  const rowMut = useMutation({ mutationFn: (v: { id: number; a: string }) => act(v.id, v.a), onSuccess: inval });
  const bulkMut = useMutation({
    mutationFn: (a: string) => bulk([...selected], a),
    onSuccess: () => {
      setSelected(new Set());
      inval();
    },
  });

  const setViewPersist = (v: "grid" | "table") => {
    setView(v);
    localStorage.setItem(VIEW_KEY, v);
  };
  const toggle = (id: number) =>
    setSelected((s) => {
      const n = new Set(s);
      n.has(id) ? n.delete(id) : n.add(id);
      return n;
    });
  const openDetail = (id: number) => {
    const next = new URLSearchParams(params);
    next.set("sel", String(id));
    setParams(next, { replace: true });
  };
  const closeDetail = () => {
    const next = new URLSearchParams(params);
    next.delete("sel");
    setParams(next, { replace: true });
  };

  const selRow =
    shown.find((r: Suggestion) => r.id === Number(sel)) ?? rows.find((r: Suggestion) => r.id === Number(sel)) ?? null;

  return (
    <div className="flex h-full">
      <div className="flex-1 min-w-0 flex flex-col">
        <TopBar title={title} count={shown.length} view={view} onView={setViewPersist}>
          <FilterBar value={filters} onChange={setFilters} search={search} onSearch={setSearch} years={years} sources={sourceOptions} genreGroups={genreOptions} />
        </TopBar>
        <div className="flex-1 overflow-auto p-6">
          {shown.length === 0 ? (
            <div className="flex h-full min-h-[16rem] flex-col items-center justify-center gap-1 text-center">
              <p className="font-display text-base font-medium text-fg">
                No {SECTION_LABEL[state] ?? title.toLowerCase()} albums
              </p>
              <p className="text-sm text-fg-muted">
                {search.trim()
                  ? `No matches for "${search.trim()}" — try a different search.`
                  : "Nothing here yet. Check back after the next refresh."}
              </p>
            </div>
          ) : view === "grid" ? (
            <PosterGrid
              rows={shown}
              matched={matched}
              selected={selected}
              onToggle={toggle}
              selectedDetailId={sel ? Number(sel) : null}
              onSelectDetail={openDetail}
              onAction={(id, a) => rowMut.mutate({ id, a })}
            />
          ) : (
            <DataTable
              rows={shown}
              matched={matched}
              selected={selected}
              onToggle={toggle}
              selectedDetailId={sel ? Number(sel) : null}
              onSelectDetail={openDetail}
              onAction={(id, a) => rowMut.mutate({ id, a })}
            />
          )}
        </div>
        <BulkBar count={selected.size} onBulk={(a) => bulkMut.mutate(a)} />
      </div>
      {selRow && (
        <DetailDrawer
          suggestion={selRow}
          matchedGenres={matched}
          onAction={(id, a) => rowMut.mutate({ id, a })}
          onClose={closeDetail}
        />
      )}
    </div>
  );
}
