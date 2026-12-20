const MAP: Record<string, string> = {
  pending: "text-status-pending bg-status-pending/10",
  approved: "text-status-approved bg-status-approved/10",
  banned: "text-status-banned bg-status-banned/10",
  removed: "text-status-removed bg-status-removed/10",
};

export default function StatusBadge({ state }: { state: string }) {
  return (
    <span className={`inline-flex items-center px-1.5 py-0.5 rounded-sm text-xs font-medium capitalize ${MAP[state] ?? "text-fg-muted bg-surface-2"}`}>
      {state}
    </span>
  );
}
