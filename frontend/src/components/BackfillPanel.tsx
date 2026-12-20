import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getBackfillOverview, startDiscover, startBackfillYear } from "../api";

const btn =
  "px-2.5 py-1 rounded-md text-xs font-medium bg-accent text-accent-fg hover:opacity-90 " +
  "disabled:opacity-40 disabled:cursor-not-allowed transition-opacity outline-hidden " +
  "focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface";

export default function BackfillPanel() {
  const qc = useQueryClient();
  const [blocked, setBlocked] = useState<string | null>(null);

  const { data } = useQuery({
    queryKey: ["backfillOverview"],
    queryFn: getBackfillOverview,
    refetchInterval: (q) => (q.state.data?.job.running ? 2000 : false),
  });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["backfillOverview"] });
  const onStart = (r: { started: boolean; reason?: string }) => {
    if (r.started) { setBlocked(null); invalidate(); }
    else setBlocked(r.reason ?? "already running");
  };
  const discover = useMutation({ mutationFn: startDiscover, onSuccess: onStart });
  const fetchYear = useMutation({ mutationFn: startBackfillYear, onSuccess: onStart });

  const job = data?.job;
  const running = job?.running ?? false;

  return (
    <div className="space-y-3">
      <p className="text-xs text-fg-faint">
        Discover how far back each source goes, then fetch history one year at a time.
        The first discovery probes the sources and can take a few minutes.
      </p>

      {running && job?.status === "probing" && (
        <p className="text-xs text-fg-muted">Probing sources… this can take a few minutes.</p>
      )}

      {!data ? null : !data.discovered ? (
        <button className={btn} disabled={running} onClick={() => discover.mutate()}>
          {running ? "Working…" : "Discover available years"}
        </button>
      ) : (
        <>
          <div className="flex items-center justify-between">
            <span className="text-xs text-fg-muted">
              {data.years.length} year{data.years.length === 1 ? "" : "s"} available
            </span>
            <button
              className="text-xs text-fg-faint underline hover:text-fg disabled:opacity-40 disabled:no-underline"
              disabled={running}
              onClick={() => discover.mutate()}
            >
              Re-discover
            </button>
          </div>
          <div className="max-h-64 overflow-auto rounded-md border border-border divide-y divide-border">
            {data.years.map((y) => {
              const active = running && job?.current_year === y.year;
              return (
                <div key={y.year} data-year={y.year}
                  className="flex items-center justify-between px-3 py-1.5 text-sm">
                  <span className="font-mono tabular-nums text-fg">{y.year}</span>
                  <span className="text-xs text-fg-faint">{y.count} suggestions</span>
                  <button className={btn} disabled={running}
                    aria-label={`Fetch ${y.year}`}
                    onClick={() => fetchYear.mutate(y.year)}>
                    {active ? "Fetching…" : "Fetch"}
                  </button>
                </div>
              );
            })}
          </div>
        </>
      )}

      {blocked && <span className="block text-xs text-status-banned">Can't start: {blocked}</span>}
      {!running && job?.status === "failed" && job?.error && (
        <span className="block text-xs text-status-banned">Failed: {job.error}</span>
      )}
    </div>
  );
}
