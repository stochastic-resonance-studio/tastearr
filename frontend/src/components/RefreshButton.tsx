import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { refresh, refreshStatus } from "../api";
import type { RefreshProgress } from "../types";

export function progressText(p?: RefreshProgress | null): string {
  if (!p || !p.phase) return "Working…";
  if (p.phase === "scraping")
    return `Scraping ${p.source ?? "sources"}… (${p.scraped ?? 0} found)`;
  if (p.phase === "resolving")
    return `Resolving ${p.resolve_done ?? 0}/${p.resolve_total ?? 0} via MusicBrainz…`;
  if (p.phase === "starting") return "Starting…";
  if (p.phase === "done") return "Finishing…";
  return "Working…";
}

export default function RefreshButton() {
  const qc = useQueryClient();
  const { data: status } = useQuery({
    queryKey: ["refreshStatus"], queryFn: refreshStatus,
    refetchInterval: (q) => (q.state.data?.running ? 2000 : false) });
  const mut = useMutation({
    mutationFn: refresh,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["refreshStatus"] }) });
  return (
    <div className="flex flex-col gap-1">
      <button onClick={() => mut.mutate()} disabled={status?.running}
        className="w-full px-3 py-1.5 rounded-md text-sm font-medium bg-accent text-accent-fg
                   hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed transition-opacity outline-hidden
                   focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface">
        {status?.running ? "Refreshing…" : "Refresh"}
      </button>
      {status?.running && (
        <span className="text-xs text-fg-faint">{progressText(status.progress)}</span>
      )}
      {status?.last_error && (
        <span className="text-xs text-status-banned">Last error: {status.last_error}</span>
      )}
      {!status?.running && !status?.last_error && status?.last_result && (
        <span className="text-xs text-fg-faint">
          Last run: {String(status.last_result.suggestions_upserted ?? "")} suggestions
          {Number(status.last_result.newly_downloaded ?? 0) > 0 &&
            ` · ${String(status.last_result.newly_downloaded)} new in library`}
        </span>
      )}
    </div>
  );
}
