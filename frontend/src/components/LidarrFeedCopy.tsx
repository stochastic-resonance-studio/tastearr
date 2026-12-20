import { useState } from "react";
import { lidarrFeedUrl } from "../lib/links";

// Copies the /artists.json import-list URL to the clipboard. Two presentations:
// "nav" matches the sidebar's bottom-column links; "field" matches SettingsPage
// labeled inputs, showing the URL read-only beside a Copy button.
function useCopyFeed() {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(lidarrFeedUrl());
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard denied (e.g. insecure context) — no-op, URL still visible in field variant */
    }
  };
  return { copied, copy };
}

export default function LidarrFeedCopy({ variant }: { variant: "nav" | "field" }) {
  const { copied, copy } = useCopyFeed();

  if (variant === "nav") {
    return (
      <button
        type="button"
        onClick={copy}
        title={lidarrFeedUrl()}
        className="flex w-full items-center gap-2.5 px-3 py-2 rounded-md text-sm font-medium transition-colors outline-hidden
                   focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface
                   text-fg-muted hover:bg-surface-2 hover:text-fg"
      >
        <span className="flex-1 text-left">Lidarr feed</span>
        <span className="text-xs text-fg-faint">{copied ? "Copied!" : "Copy"}</span>
      </button>
    );
  }

  return (
    <label className="block">
      <span className="text-xs font-medium text-fg-muted">Import-list feed URL</span>
      <div className="mt-1 flex gap-2">
        <input
          readOnly
          value={lidarrFeedUrl()}
          onFocus={(e) => e.target.select()}
          className="w-full rounded-md border border-border bg-surface px-3 py-1.5 text-sm text-fg
                     focus:outline-hidden focus:ring-2 focus:ring-accent/50 focus:border-accent transition-colors"
        />
        <button
          type="button"
          onClick={copy}
          className="shrink-0 px-3 py-1.5 rounded-md text-sm font-medium bg-surface-2 text-fg-muted hover:text-fg hover:bg-border transition-colors outline-hidden
                     focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
        >
          {copied ? "Copied!" : "Copy"}
        </button>
      </div>
      <p className="text-xs text-fg-faint mt-1">Add as a Custom List in Lidarr. Serves approved artists; banned are excluded.</p>
    </label>
  );
}
