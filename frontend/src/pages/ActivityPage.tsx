import { useEffect, useRef, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getActivity, getUpstreams, getStats, refreshStatus, getBackfillOverview } from "../api";
import type { ActivityEvent } from "../types";

const LEVEL_CLASS: Record<string, string> = {
  ERROR: "text-status-banned",
  WARNING: "text-status-pending",
};

function Chip({ name, ok, detail, latency }: { name: string; ok: boolean; detail: string; latency: number }) {
  return (
    <div className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-1.5">
      <span className={`h-2 w-2 rounded-full ${ok ? "bg-status-approved" : "bg-status-banned"}`} aria-hidden="true" />
      <span className="text-sm font-medium capitalize text-fg">{name}</span>
      <span className="text-xs text-fg-faint">{ok ? `${latency}ms` : detail}</span>
    </div>
  );
}

export default function ActivityPage() {
  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const [since, setSince] = useState(0);
  const [level, setLevel] = useState<"all" | "warn">("all");
  const logRef = useRef<HTMLDivElement>(null);

  const qc = useQueryClient();
  const { data: up } = useQuery({
    queryKey: ["upstreams"],
    queryFn: () => getUpstreams(false),
    refetchOnWindowFocus: false,
  });
  // Recheck must force past the backend's 15s cache — refetch() would reuse the
  // getUpstreams(false) closure, so use a forcing mutation and seed the cache.
  const recheck = useMutation({
    mutationFn: () => getUpstreams(true),
    onSuccess: (data) => qc.setQueryData(["upstreams"], data),
  });
  const checking = recheck.isPending;
  const { data: stats } = useQuery({ queryKey: ["stats"], queryFn: getStats });
  const { data: refresh } = useQuery({
    queryKey: ["refreshStatus"], queryFn: refreshStatus,
    refetchInterval: (q) => (q.state.data?.running ? 2000 : false),
  });
  const { data: overview } = useQuery({
    queryKey: ["backfillOverview"], queryFn: getBackfillOverview,
    refetchInterval: (q) => (q.state.data?.job.running ? 2000 : false),
  });
  const { data: poll } = useQuery({
    queryKey: ["activity", since], queryFn: () => getActivity(since), refetchInterval: 3000,
  });

  useEffect(() => {
    if (!poll) return;
    if (poll.events.length) {
      setEvents((prev) => [...prev, ...poll.events].slice(-500));
      setSince(poll.max_seq);
    } else if (since === 0 && poll.max_seq > 0) {
      setSince(poll.max_seq);
    }
  }, [poll]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [events]);

  const shown = level === "all" ? events : events.filter((e) => e.level === "WARNING" || e.level === "ERROR");
  const job = overview?.job;
  const lastUpserted = refresh?.last_result
    ? String((refresh.last_result as Record<string, unknown>).suggestions_upserted ?? "?")
    : null;

  return (
    <div className="max-w-3xl px-6 py-6 space-y-5">
      <div>
        <h1 className="font-display text-xl font-semibold tracking-tight text-fg">Activity</h1>
        <p className="mt-0.5 text-sm text-fg-muted">Live status and recent events.</p>
      </div>

      <section className="space-y-4 rounded-lg border border-border bg-surface p-5">
        <div className="flex items-center justify-between">
          <h2 className="font-display text-base font-semibold text-fg">Upstreams</h2>
          <button
            onClick={() => recheck.mutate()}
            disabled={checking}
            className="text-xs text-fg-faint underline hover:text-fg disabled:opacity-40 disabled:no-underline"
          >
            {checking ? "Checking…" : "Recheck"}
          </button>
        </div>
        <div className="flex flex-wrap gap-2">
          {up ? (
            Object.entries(up.upstreams).map(([name, u]) => (
              <Chip key={name} name={name} ok={u.ok} detail={u.detail} latency={u.latency_ms} />
            ))
          ) : (
            <span className="text-xs text-fg-faint">Checking…</span>
          )}
        </div>

        <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          {(["pending", "approved", "banned", "removed"] as const).map((k) => (
            <div key={k}>
              <div className="text-xs capitalize text-fg-faint">{k}</div>
              <div className="font-mono tabular-nums text-fg">{stats?.[k] ?? "—"}</div>
            </div>
          ))}
        </div>

        <div className="space-y-1 text-xs text-fg-muted">
          <div>
            Refresh:{" "}
            {refresh?.running ? "running…"
              : refresh?.last_error ? <span className="text-status-banned">error: {refresh.last_error}</span>
              : lastUpserted !== null ? `last run upserted ${lastUpserted}`
              : "idle"}
          </div>
          <div>
            Backfill:{" "}
            {job?.running ? `${job.status} ${job.current_year ?? ""} (${job.years_done}/${job.years_total})`
              : job?.status === "failed" ? <span className="text-status-banned">failed: {job.error}</span>
              : job?.status ?? "idle"}
          </div>
        </div>
      </section>

      <section className="overflow-hidden rounded-lg border border-border bg-surface">
        <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
          <h2 className="font-display text-base font-semibold text-fg">Activity log</h2>
          <div className="flex gap-1 text-xs">
            <button
              onClick={() => setLevel("all")}
              className={level === "all" ? "font-medium text-accent" : "text-fg-faint hover:text-fg"}
            >
              All
            </button>
            <span className="text-fg-faint">·</span>
            <button
              onClick={() => setLevel("warn")}
              className={level === "warn" ? "font-medium text-accent" : "text-fg-faint hover:text-fg"}
            >
              Warnings &amp; errors
            </button>
          </div>
        </div>
        <div ref={logRef} className="max-h-96 space-y-0.5 overflow-auto px-4 py-3 font-mono text-xs">
          {shown.length === 0 ? (
            <div className="text-fg-faint">No events yet.</div>
          ) : (
            shown.map((e) => (
              <div key={e.seq} className="flex gap-2">
                <span className="shrink-0 text-fg-faint">{new Date(e.ts).toLocaleTimeString()}</span>
                <span className={`w-16 shrink-0 ${LEVEL_CLASS[e.level] ?? "text-fg-muted"}`}>{e.level}</span>
                <span className={LEVEL_CLASS[e.level] ?? "text-fg"}>{e.message}</span>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
}
