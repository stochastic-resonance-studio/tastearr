import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getProfile, setGenreTier, setMacroTier, rerankProfile } from "../api";
import type { GenreTier, Profile } from "../types";

const TIERS: { tier: GenreTier; icon: string; label: string }[] = [
  { tier: "love", icon: "♥", label: "Love" },
  { tier: "neutral", icon: "●", label: "Neutral" },
  { tier: "block", icon: "⊘", label: "Block" },
];

const TIER_ACTIVE_CLASS: Record<GenreTier, string> = {
  love: "bg-status-approved/15 text-status-approved border-status-approved/40",
  neutral: "bg-surface-2 text-fg border-border",
  block: "bg-status-banned/15 text-status-banned border-status-banned/40",
};

function Tile({ label, value }: { label: string; value: number | undefined }) {
  return (
    <div className="rounded-lg border border-border bg-surface p-4">
      <div className="text-xs text-fg-faint">{label}</div>
      <div className="font-mono text-2xl tabular-nums text-fg">{value ?? "–"}</div>
    </div>
  );
}

function TierButtons({ genre, active, onSet }: { genre: string; active: GenreTier; onSet: (t: GenreTier) => void }) {
  return (
    <div className="flex gap-1">
      {TIERS.map(({ tier, icon, label }) => (
        <button
          key={tier}
          type="button"
          aria-label={`${tier} ${genre}`}
          title={label}
          onClick={() => onSet(tier)}
          className={`flex h-7 w-7 items-center justify-center rounded-md border text-sm transition-colors outline-hidden
                      focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface
                      ${active === tier ? TIER_ACTIVE_CLASS[tier] : "border-border text-fg-faint hover:text-fg hover:border-fg-faint"}`}
        >
          {icon}
        </button>
      ))}
    </div>
  );
}

function ReviewChips({
  title, items, onClear,
}: { title: string; items: { genre: string; weight: number }[]; onClear: (genre: string) => void }) {
  return (
    <div className="space-y-2">
      <h2 className="font-display text-base font-semibold text-fg">{title}</h2>
      {items.length === 0 ? (
        <p className="text-xs text-fg-faint">None yet.</p>
      ) : (
        <div className="flex flex-wrap gap-2">
          {items.map((g) => (
            <div
              key={g.genre}
              className="flex items-center gap-1.5 rounded-full border border-border bg-surface px-3 py-1 text-xs text-fg"
            >
              <span>{g.genre} · {g.weight}</span>
              <button
                type="button"
                aria-label={`clear ${g.genre}`}
                onClick={() => onClear(g.genre)}
                className="text-fg-faint hover:text-fg outline-hidden focus-visible:ring-2 focus-visible:ring-accent rounded-sm"
              >
                ×
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function TastePage() {
  const qc = useQueryClient();
  const { data, isPending } = useQuery({ queryKey: ["profile"], queryFn: getProfile });
  const [expandedMacros, setExpandedMacros] = useState<Set<string>>(new Set());

  const tierMutation = useMutation({
    mutationFn: ({ genre, tier }: { genre: string; tier: GenreTier }) => setGenreTier(genre, tier),
    onMutate: async ({ genre, tier }) => {
      await qc.cancelQueries({ queryKey: ["profile"] });
      const previous = qc.getQueryData<Profile>(["profile"]);
      if (previous) {
        // keep the Loved/Blocked review lists in sync optimistically too, so a
        // chip clear (→ neutral) or a bar toggle reflects instantly instead of
        // waiting for the onSettled refetch.
        const weight =
          previous.top_genres.find((g) => g.genre === genre)?.weight ??
          previous.loved.find((x) => x.genre === genre)?.weight ??
          previous.blocked.find((x) => x.genre === genre)?.weight ?? 0;
        const strip = (list: { genre: string; weight: number }[]) =>
          list.filter((x) => x.genre !== genre);
        qc.setQueryData<Profile>(["profile"], {
          ...previous,
          top_genres: previous.top_genres.map((g) => (g.genre === genre ? { ...g, tier } : g)),
          loved: tier === "love" ? [...strip(previous.loved), { genre, weight }] : strip(previous.loved),
          blocked: tier === "block" ? [...strip(previous.blocked), { genre, weight }] : strip(previous.blocked),
          macro_groups: previous.macro_groups.map((mg) => ({
            ...mg,
            genres: mg.genres.map((c) =>
              c.genre === genre ? { ...c, tier, explicit: tier !== "neutral" } : c),
          })),
        });
      }
      return { previous };
    },
    onError: (_err, _vars, context) => {
      if (context?.previous) qc.setQueryData(["profile"], context.previous);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ["profile"] }),
  });

  const macroMutation = useMutation({
    mutationFn: ({ macro, tier }: { macro: string; tier: GenreTier }) => setMacroTier(macro, tier),
    onMutate: async ({ macro, tier }) => {
      await qc.cancelQueries({ queryKey: ["profile"] });
      const previous = qc.getQueryData<Profile>(["profile"]);
      if (previous) {
        qc.setQueryData<Profile>(["profile"], {
          ...previous,
          macro_groups: previous.macro_groups.map((mg) =>
            mg.macro === macro
              ? { ...mg, tier, genres: mg.genres.map((c) => (c.explicit ? c : { ...c, tier })) }
              : mg),
        });
      }
      return { previous };
    },
    onError: (_e, _v, ctx) => { if (ctx?.previous) qc.setQueryData(["profile"], ctx.previous); },
    onSettled: () => qc.invalidateQueries({ queryKey: ["profile"] }),
  });
  const setMacro = (macro: string, tier: GenreTier) => macroMutation.mutate({ macro, tier });

  const rerank = useMutation({ mutationFn: rerankProfile });

  const setTier = (genre: string, tier: GenreTier) => tierMutation.mutate({ genre, tier });

  const maxEra = data ? Math.max(1, ...data.eras.map((e) => e.count)) : 1;
  const hasLibrary = (data?.total_artists ?? 0) > 0;

  return (
    <div className="max-w-3xl px-6 py-6 space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-xl font-semibold tracking-tight text-fg">Taste</h1>
          <p className="mt-0.5 text-sm text-fg-muted">A picture of what you listen to.</p>
        </div>
        <div className="flex items-center gap-2">
          {rerank.isSuccess && (
            <span className="text-xs text-fg-faint">Re-scored {rerank.data.rescored} suggestion{rerank.data.rescored === 1 ? "" : "s"}.</span>
          )}
          <button
            type="button"
            onClick={() => rerank.mutate()}
            disabled={rerank.isPending}
            className="px-3 py-1.5 rounded-md text-sm font-medium bg-accent text-accent-fg hover:opacity-90 transition-opacity outline-hidden
                       focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg disabled:opacity-50"
          >
            {rerank.isPending ? "Re-ranking…" : "Re-rank now"}
          </button>
        </div>
      </div>

      {isPending ? (
        <div role="status" className="rounded-lg border border-border bg-surface-2 px-4 py-3 text-sm text-fg-muted">
          Loading your library…
        </div>
      ) : !hasLibrary && (
        <div className="rounded-lg border border-border bg-surface-2 px-4 py-3 text-sm text-fg-muted">
          Connect Lidarr to see your taste.
        </div>
      )}

      <div className="grid grid-cols-3 gap-3">
        <Tile label="Artists" value={data?.total_artists} />
        <Tile label="Albums" value={data?.total_albums} />
        <Tile label="Genres" value={data?.total_genres} />
      </div>

      {hasLibrary && (
        <>
          <section className="space-y-3 rounded-lg border border-border bg-surface p-5">
            <h2 className="font-display text-base font-semibold text-fg">Top genres</h2>
            <div className="space-y-1">
              {data?.macro_groups.map((mg) => {
                const open = expandedMacros.has(mg.macro);
                return (
                  <div key={mg.macro}>
                    <div className="flex items-center gap-3">
                      <button type="button" aria-label={`toggle ${mg.macro}`} aria-expanded={open}
                        onClick={() => setExpandedMacros((p) => {
                          const n = new Set(p); n.has(mg.macro) ? n.delete(mg.macro) : n.add(mg.macro); return n;
                        })}
                        className="w-32 shrink-0 truncate text-left text-sm font-medium text-fg">
                        {open ? "▾" : "▸"} {mg.macro} <span className="text-xs text-fg-faint">{mg.weight}</span>
                      </button>
                      <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-2">
                        <div className="h-full rounded-full bg-accent" style={{ width: `${mg.share * 100}%` }} />
                      </div>
                      <TierButtons genre={mg.macro} active={mg.tier} onSet={(t) => setMacro(mg.macro, t)} />
                    </div>
                    {open && (
                      <div className="ml-6 mt-1 space-y-1">
                        {mg.genres.map((c) => (
                          <div key={c.genre} className="flex items-center gap-3">
                            <div className="w-28 shrink-0 truncate text-sm text-fg">{c.genre}</div>
                            <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-2">
                              <div className="h-full rounded-full bg-accent/70" style={{ width: `${c.share * 100}%` }} />
                            </div>
                            <div className={c.explicit ? "" : "opacity-40"}>
                              <TierButtons genre={c.genre} active={c.tier} onSet={(t) => setTier(c.genre, t)} />
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </section>

          <section className="space-y-3 rounded-lg border border-border bg-surface p-5">
            <h2 className="font-display text-base font-semibold text-fg">Top artists</h2>
            <div className="flex flex-wrap gap-2">
              {data?.top_artists.map((a) => (
                <span key={a.name} className="rounded-full border border-border bg-surface-2 px-3 py-1 text-xs text-fg">
                  {a.name} · {a.album_count}
                </span>
              ))}
            </div>
          </section>

          <section className="space-y-3 rounded-lg border border-border bg-surface p-5">
            <h2 className="font-display text-base font-semibold text-fg">Eras</h2>
            <div className="flex items-end gap-2" style={{ height: 96 }}>
              {data?.eras.map((e) => (
                <div key={e.decade} className="flex flex-1 flex-col items-center gap-1">
                  <div
                    className="w-full rounded-t-sm bg-accent"
                    style={{ height: `${(e.count / maxEra) * 100}%` }}
                  />
                  <div className="text-[11px] text-fg-faint">{e.decade}s</div>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-lg border border-border bg-surface p-5">
            <p className="text-sm text-fg">{data?.summary.headline}</p>
          </section>
        </>
      )}

      <section className="grid gap-5 rounded-lg border border-border bg-surface p-5 sm:grid-cols-2">
        <ReviewChips title="Loved" items={data?.loved ?? []} onClear={(genre) => setTier(genre, "neutral")} />
        <ReviewChips title="Blocked" items={data?.blocked ?? []} onClear={(genre) => setTier(genre, "neutral")} />
      </section>

      {hasLibrary && (
        <section className="space-y-2 rounded-lg border border-border bg-surface p-5">
          <h2 className="font-display text-base font-semibold text-fg">Recently added</h2>
          <ul className="space-y-1 text-sm text-fg">
            {data?.recent.map((r) => (
              <li key={r.name} className="flex items-center justify-between">
                <span>{r.name}</span>
                <span className="text-xs text-fg-faint">
                  {r.added ? new Date(r.added).toLocaleDateString() : "—"}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
