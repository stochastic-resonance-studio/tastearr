export default function BulkBar({ count, onBulk }: { count: number; onBulk: (a: string) => void }) {
  if (count === 0) return null;
  return (
    <div className="sticky bottom-0 flex items-center gap-2 mt-3 px-3 py-2 border-t border-border bg-surface">
      <span className="text-sm font-medium text-fg">
        <span className="font-mono tabular-nums text-accent">{count}</span> selected
      </span>
      <div className="ml-auto flex items-center gap-1.5">
        {["approve", "ban", "remove", "reset"].map((a) => (
          <button
            key={a}
            type="button"
            onClick={() => onBulk(a)}
            className={
              "px-2.5 py-1 rounded-md text-sm font-medium capitalize transition-colors outline-hidden " +
              "focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface " +
              (a === "approve"
                ? "bg-accent text-accent-fg hover:opacity-90"
                : "bg-surface-2 text-fg-muted hover:text-fg hover:bg-border")
            }
          >
            {a}
          </button>
        ))}
      </div>
    </div>
  );
}
