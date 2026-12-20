import type { ReactNode } from "react";

export default function TopBar({
  title,
  count,
  view,
  onView,
  children,
}: {
  title: string;
  count: number;
  view: "grid" | "table";
  onView: (v: "grid" | "table") => void;
  children?: ReactNode;
}) {
  return (
    <div className="sticky top-0 z-10 bg-bg/80 backdrop-blur-sm border-b border-border px-6 py-4">
      <div className="flex items-center gap-3">
        <h1 className="font-display text-xl font-semibold tracking-tight text-fg">{title}</h1>
        <span className="font-mono tabular-nums text-sm text-fg-faint">{count}</span>

        <div className="ml-auto flex items-center gap-0.5 bg-surface-2 rounded-md p-0.5">
          {(["grid", "table"] as const).map((v) => (
            <button
              key={v}
              type="button"
              onClick={() => onView(v)}
              aria-pressed={view === v}
              className={
                "px-3 py-1 rounded-sm text-sm font-medium capitalize transition-colors outline-hidden " +
                "focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface-2 " +
                (view === v
                  ? "bg-accent text-accent-fg"
                  : "text-fg-muted hover:text-fg")
              }
            >
              {v}
            </button>
          ))}
        </div>
      </div>
      {children && <div className="mt-3">{children}</div>}
    </div>
  );
}
