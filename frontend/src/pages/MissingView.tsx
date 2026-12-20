import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getMissing, missingAction, getSeedForm } from "../api";
import type { UnmatchedItem, SeedForm } from "../types";

// No "submitted" tab: opening the MB form can't tell us whether the user actually
// submitted the edit on MusicBrainz, so we never claim it. A row leaves "pending"
// only when a later refresh finds the release on MB and auto-resolves it.
const STATES = ["pending", "ignored", "resolved"] as const;

function fmt(ms: number | null): string {
  if (!ms) return "";
  const s = Math.round(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export default function MissingView() {
  const qc = useQueryClient();
  const [state, setState] = useState<string>("pending");
  const [preview, setPreview] = useState<{ id: number; seed: SeedForm } | null>(null);
  const [loadingId, setLoadingId] = useState<number | null>(null);

  const { data: rows = [] } = useQuery({
    queryKey: ["missing", state],
    queryFn: () => getMissing(state),
  });

  const inval = () => {
    qc.invalidateQueries({ queryKey: ["missing"] });
    qc.invalidateQueries({ queryKey: ["stats"] });
  };
  const action = useMutation({
    mutationFn: ({ id, a }: { id: number; a: string }) => missingAction(id, a),
    onSuccess: inval,
  });

  const openPreview = (id: number) => {
    setLoadingId(id);
    getSeedForm(id)
      .then((seed) => {
        setPreview({ id, seed });
        if (seed.existing_mb) {
          qc.invalidateQueries({ queryKey: ["missing"] });
          qc.invalidateQueries({ queryKey: ["stats"] });
        }
      })
      .catch((e) => console.error("Failed to load MusicBrainz seed", e))
      .finally(() => setLoadingId(null));
  };

  // Submit the hidden POST form into a tab opened synchronously on THIS click
  // (inside the user gesture, so it isn't popup-blocked). MB seeds only via POST.
  // We do NOT change the row's state here: opening the seeded form is not proof the
  // user submitted the edit on MusicBrainz. The row stays pending and auto-resolves
  // on the next refresh once the release actually appears on MB.
  const openMbForm = () => {
    if (!preview) return;
    const { id, seed } = preview;
    const target = `mb_seed_${id}`;
    window.open("", target);
    const form = document.createElement("form");
    form.method = "POST";
    form.action = seed.action;
    form.target = target;
    for (const [name, value] of Object.entries(seed.fields)) {
      const input = document.createElement("input");
      input.type = "hidden";
      input.name = name;
      input.value = value;
      form.appendChild(input);
    }
    document.body.appendChild(form);
    form.submit();
    form.remove();
    setPreview(null);
  };

  const enr = preview?.seed.enrichment;

  return (
    <div className="p-6">
      <div className="mb-4">
        <h1 className="font-display text-xl font-semibold text-fg">Missing from MusicBrainz</h1>
        <p className="text-sm text-fg-muted">Albums with no MusicBrainz match. Create them on MB, then a later refresh links them automatically.</p>
      </div>

      <div className="mb-4 flex gap-2">
        {STATES.map((s) => (
          <button key={s} onClick={() => setState(s)}
            className={"px-3 py-1 rounded-md text-sm capitalize " +
              (state === s ? "bg-accent/10 text-accent" : "text-fg-muted hover:bg-surface-2")}>
            {s}
          </button>
        ))}
      </div>

      <table className="w-full text-sm">
        <thead className="text-left text-fg-faint border-b border-border">
          <tr>
            <th className="py-2 pr-4">Artist</th><th className="py-2 pr-4">Album</th>
            <th className="py-2 pr-4">Year</th><th className="py-2 pr-4">Sources</th>
            <th className="py-2 pr-4">Reason</th><th className="py-2 pr-4">State</th>
            <th className="py-2 pr-4"></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r: UnmatchedItem) => (
            <tr key={r.id} className="border-b border-border/50">
              <td className="py-2 pr-4 text-fg">{r.artist_name}</td>
              <td className="py-2 pr-4 text-fg">{r.album_name}</td>
              <td className="py-2 pr-4 text-fg-muted">{r.year ?? "—"}</td>
              <td className="py-2 pr-4 text-fg-muted">{r.sources.join(", ")}</td>
              <td className="py-2 pr-4 text-fg-muted">{r.reason === "no_result" ? "not found" : "low confidence"}</td>
              <td className="py-2 pr-4 text-fg-muted capitalize">{r.state}</td>
              <td className="py-2 pr-4">
                <div className="flex gap-2 justify-end">
                  <button onClick={() => openPreview(r.id)} disabled={loadingId === r.id}
                    className="px-2.5 py-1 rounded-md text-xs font-medium bg-accent/10 text-accent hover:bg-accent/20 disabled:opacity-50">
                    {loadingId === r.id ? "Loading…" : "Create on MB"}
                  </button>
                  <button onClick={() => action.mutate({ id: r.id, a: "ignore" })}
                    className="px-2.5 py-1 rounded-md text-xs font-medium text-fg-muted hover:bg-surface-2">
                    Ignore
                  </button>
                </div>
              </td>
            </tr>
          ))}
          {rows.length === 0 && (
            <tr><td colSpan={7} className="py-8 text-center text-fg-faint">Nothing here.</td></tr>
          )}
        </tbody>
      </table>

      {preview && (enr || preview.seed.existing_mb || preview.seed.possible_mb) && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50"
             onClick={() => setPreview(null)}>
          <div className="bg-surface border border-border rounded-lg max-w-lg w-full max-h-[85vh] overflow-auto p-5"
               onClick={(e) => e.stopPropagation()}>
            {!preview.seed.existing_mb && preview.seed.possible_mb && (
              <div className="mb-4 rounded-md border border-amber-500/40 bg-amber-500/10 p-3">
                <div className="text-fg font-medium text-sm">⚠ Possibly already on MusicBrainz</div>
                <p className="mt-1 text-xs text-fg-muted">
                  A fuzzy name match — likely exists as{" "}
                  <span className="text-fg">{preview.seed.possible_mb.artist_name}</span>. Check this
                  before creating, to avoid a duplicate.
                </p>
                <a className="mt-1 inline-block text-xs underline text-accent"
                   href={preview.seed.possible_mb.url} target="_blank" rel="noreferrer">
                  {preview.seed.possible_mb.url}
                </a>
              </div>
            )}
            {preview.seed.existing_mb ? (
              <div>
                <div className="text-fg font-medium">✓ Already on MusicBrainz</div>
                <p className="mt-2 text-sm text-fg-muted">
                  This release already exists — no need to create it. It's been marked resolved.
                </p>
                <a className="mt-2 inline-block text-sm underline text-accent"
                   href={preview.seed.existing_mb.url} target="_blank" rel="noreferrer">
                  {preview.seed.existing_mb.url}
                </a>
              </div>
            ) : enr && enr.matched ? (
              <>
                <div className="flex gap-4">
                  {enr.cover_url && (
                    <img src={enr.cover_url} alt="" className="w-24 h-24 rounded-sm object-cover shrink-0" />
                  )}
                  <div className="min-w-0">
                    <div className="text-fg font-medium">{enr.album}</div>
                    <div className="text-fg-muted text-sm">{enr.artist}</div>
                    <div className="text-fg-faint text-xs mt-1">
                      matched on {enr.source} · {enr.tracks.length} tracks
                    </div>
                  </div>
                </div>
                <ol className="mt-4 space-y-1 text-sm">
                  {enr.tracks.map((t) => (
                    <li key={t.position} className="flex justify-between gap-4">
                      <span className="text-fg truncate">{t.position}. {t.title}</span>
                      <span className="text-fg-faint tabular-nums">{fmt(t.length_ms)}</span>
                    </li>
                  ))}
                </ol>
                {enr.cover_url && (
                  <p className="mt-4 text-xs text-fg-faint">
                    MusicBrainz can't be seeded with cover art — after you create the release,{" "}
                    <button className="underline" onClick={() => window.open(enr.cover_url!, "_blank")}>
                      open the cover image
                    </button>{" "}to add it to the Cover Art Archive.
                  </p>
                )}
              </>
            ) : (
              <p className="text-sm text-fg-muted">
                No track data found on iTunes, Deezer, or Discogs — the release will be created with basic info only.
              </p>
            )}
            <div className="mt-5 flex justify-end gap-2">
              <button onClick={() => setPreview(null)}
                className="px-3 py-1.5 rounded-md text-sm text-fg-muted hover:bg-surface-2">
                Close
              </button>
              {preview.seed.existing_mb ? (
                <button onClick={() => { window.open(preview.seed.existing_mb!.url, "_blank"); setPreview(null); }}
                  className="px-3 py-1.5 rounded-md text-sm font-medium bg-accent/10 text-accent hover:bg-accent/20">
                  Open on MusicBrainz
                </button>
              ) : (
                <button onClick={openMbForm}
                  className="px-3 py-1.5 rounded-md text-sm font-medium bg-accent/10 text-accent hover:bg-accent/20">
                  Open MB form
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
