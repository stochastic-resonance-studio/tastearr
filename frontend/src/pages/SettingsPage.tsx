import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getSettings, putSettings, testConnection } from "../api";
import type { Settings } from "../types";
import BackfillPanel from "../components/BackfillPanel";
import SourcesMultiSelect from "../components/SourcesMultiSelect";
import LidarrFeedCopy from "../components/LidarrFeedCopy";

const LIDARR_FIELDS = [
  { key: "lidarr_url", label: "Lidarr URL", placeholder: "http://localhost:8686" },
  { key: "lidarr_api_key", label: "Lidarr API key", placeholder: "••••••••", secret: true },
  { key: "flaresolverr_url", label: "FlareSolverr URL", placeholder: "http://localhost:8191" },
] as const;

const DISCOVERY_FIELDS = [
  { key: "year_from", label: "Year from", placeholder: "2024" },
  { key: "year_to", label: "Year to", placeholder: "2026" },
  { key: "love_bonus", label: "Love bonus", placeholder: "25 — score added per loved genre" },
  { key: "refresh_cron", label: "Refresh schedule (cron)", placeholder: "0 6 * * 1 — empty disables" },
  { key: "discogs_token", label: "Discogs token", placeholder: "optional — raises rate limit", secret: true },
] as const;

function Field({
  label, placeholder, value, onChange, secret = false,
}: { label: string; placeholder?: string; value: string; onChange: (v: string) => void; secret?: boolean }) {
  return (
    <label className="block">
      <span className="text-xs font-medium text-fg-muted">{label}</span>
      <input
        type={secret ? "password" : "text"}
        autoComplete={secret ? "off" : undefined}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-1.5 text-sm text-fg
                   placeholder:text-fg-faint hover:border-fg-faint focus:outline-hidden focus:ring-2
                   focus:ring-accent/50 focus:border-accent transition-colors"
      />
    </label>
  );
}

function Section({ title, description, children }: { title: string; description?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-border bg-surface p-5 space-y-4">
      <div>
        <h2 className="font-display text-base font-semibold text-fg tracking-tight">{title}</h2>
        {description && <p className="text-xs text-fg-faint mt-0.5">{description}</p>}
      </div>
      <div className="space-y-3">{children}</div>
    </section>
  );
}

export default function SettingsPage() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["settings"], queryFn: getSettings });
  const [form, setForm] = useState<Settings>({});
  const [conn, setConn] = useState<"idle" | "saved" | "invalid" | "saveFailed" | "ok" | "failed">("idle");
  useEffect(() => { if (data) setForm(data); }, [data]);

  const set = (k: string) => (v: string) => setForm({ ...form, [k]: v });

  // Secrets are never returned by the API: the field starts blank, and a blank
  // value on save keeps the stored one.
  const fieldProps = (f: { key: string; label: string; placeholder: string; secret?: boolean }) => ({
    label: f.label,
    secret: f.secret,
    placeholder: f.secret && form[`${f.key}_set`] === "true" ? "saved — leave blank to keep" : f.placeholder,
    value: form[f.key] ?? "",
    onChange: set(f.key),
  });

  const save = async () => {
    try {
      const saved = await putSettings(form);
      qc.setQueryData(["settings"], saved);
      setConn("saved");
    } catch (e) {
      // 422 = the backend rejected a value (the cron expression).
      setConn(e instanceof Error && e.message === "422" ? "invalid" : "saveFailed");
    }
  };
  const test = async () => {
    const r = await testConnection(form.lidarr_url || "", form.lidarr_api_key || "");
    setConn(r.ok ? "ok" : "failed");
  };

  const connMessage: Record<typeof conn, string> = {
    idle: "",
    saved: "Saved.",
    invalid: "Not saved — invalid refresh schedule (cron).",
    saveFailed: "Not saved — server error.",
    ok: "Connection OK",
    failed: "Connection failed",
  };
  const connClass =
    conn === "ok" ? "text-status-approved"
      : conn === "failed" || conn === "invalid" || conn === "saveFailed" ? "text-status-banned"
        : "text-fg-muted";

  return (
    <div className="max-w-2xl px-6 py-6 space-y-5">
      <div>
        <h1 className="font-display text-xl font-semibold tracking-tight text-fg">Settings</h1>
        <p className="text-sm text-fg-muted mt-0.5">Configure Lidarr connectivity and discovery behavior.</p>
      </div>

      <Section title="Lidarr" description="Connection details for your Lidarr instance.">
        {LIDARR_FIELDS.map((f) => (
          <Field key={f.key} {...fieldProps(f)} />
        ))}
        <LidarrFeedCopy variant="field" />
      </Section>

      <Section title="Discovery" description="Which years, sources, and genres to pull suggestions from.">
        {DISCOVERY_FIELDS.map((f) => (
          <Field key={f.key} {...fieldProps(f)} />
        ))}
        <p className="text-xs text-fg-faint">Genre likes/blocks now live on the Taste page.</p>
        <SourcesMultiSelect
          value={form.sources ?? ""}
          onChange={(v) => setForm({ ...form, sources: v })}
        />
        <label className="flex items-center gap-2 pt-1">
          <input
            type="checkbox"
            checked={form.auto_approve === "true"}
            onChange={(e) => setForm({ ...form, auto_approve: String(e.target.checked) })}
            className="h-4 w-4 rounded border-border accent-accent outline-hidden
                       focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
          />
          <span className="text-sm text-fg">Auto-approve compatible suggestions</span>
        </label>
      </Section>

      <Section title="Full historical discovery" description="Probe how far back each source goes, then backfill one year at a time.">
        <BackfillPanel />
      </Section>

      <div className="flex items-center gap-2">
        <button
          onClick={save}
          className="px-3 py-1.5 rounded-md text-sm font-medium bg-accent text-accent-fg hover:opacity-90 transition-opacity outline-hidden
                     focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
        >
          Save
        </button>
        <button
          onClick={test}
          className="px-3 py-1.5 rounded-md text-sm font-medium bg-surface-2 text-fg-muted hover:text-fg hover:bg-border transition-colors outline-hidden
                     focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
        >
          Test connection
        </button>
        {conn !== "idle" && (
          <span className={`text-sm ${connClass}`}>{connMessage[conn]}</span>
        )}
      </div>
    </div>
  );
}
