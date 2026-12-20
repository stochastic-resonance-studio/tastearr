// Album ownership vs. the user's Lidarr, tagged at refresh by matching album_mbid
// to Lidarr's foreignAlbumId. "downloaded" = files in the library; "wanted" = in
// Lidarr but not downloaded yet; "absent"/undefined = unknown to Lidarr (no pill).
const MAP: Record<string, { label: string; cls: string }> = {
  downloaded: { label: "In library", cls: "text-status-approved bg-status-approved/10" },
  wanted: { label: "In Lidarr", cls: "text-fg-muted bg-surface-2" },
};

export default function LidarrPill({ state }: { state?: string }) {
  const pill = state ? MAP[state] : undefined;
  if (!pill) return null;
  return (
    <span className={`inline-flex items-center px-1.5 py-0.5 rounded-sm text-xs font-medium ${pill.cls}`}>
      {pill.label}
    </span>
  );
}
