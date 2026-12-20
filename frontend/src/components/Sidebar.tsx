import { NavLink } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { getStats } from "../api";
import type { Stats } from "../types";
import RefreshButton from "./RefreshButton";
import TasteProfile from "./TasteProfile";
import LidarrFeedCopy from "./LidarrFeedCopy";

type NavItem = { to: string; label: string; key: keyof Stats | null; dot: string };

const NAV: NavItem[] = [
  { to: "/discover", label: "Discover", key: "pending", dot: "bg-status-pending" },
  { to: "/approved", label: "Approved", key: "approved", dot: "bg-status-approved" },
  { to: "/banned", label: "Banned", key: "banned", dot: "bg-status-banned" },
  { to: "/removed", label: "Removed", key: "removed", dot: "bg-status-removed" },
  { to: "/missing", label: "Missing on MB", key: "unmatched", dot: "bg-status-removed" },
  { to: "/taste", label: "Taste", key: null, dot: "bg-accent" },  // no count badge
];

export default function Sidebar() {
  const { data: stats } = useQuery({ queryKey: ["stats"], queryFn: getStats });

  return (
    <aside className="w-60 shrink-0 border-r border-border bg-surface flex flex-col h-full">
      <div className="px-4 py-5">
        <span className="font-display text-lg font-semibold tracking-tight text-fg">
          Tastearr
        </span>
      </div>

      <nav className="flex-1 px-3 space-y-1">
        {NAV.map((n) => {
          const count = n.key ? stats?.[n.key] : undefined;
          return (
            <NavLink
              key={n.to}
              to={n.to}
              className={({ isActive }) =>
                "flex items-center gap-2.5 px-3 py-2 rounded-md text-sm font-medium transition-colors outline-hidden " +
                "focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface " +
                (isActive
                  ? "bg-accent/10 text-accent"
                  : "text-fg-muted hover:bg-surface-2 hover:text-fg")
              }
            >
              <span className={`h-1.5 w-1.5 rounded-full shrink-0 ${n.dot}`} aria-hidden="true" />
              <span className="flex-1">{n.label}</span>
              {count !== undefined && count > 0 && (
                <span className="font-mono tabular-nums text-xs text-fg-faint">{count}</span>
              )}
            </NavLink>
          );
        })}
      </nav>

      <div className="p-3 border-t border-border space-y-2">
        <TasteProfile />
        <LidarrFeedCopy variant="nav" />
        <RefreshButton />
        <NavLink
          to="/activity"
          className={({ isActive }) =>
            "block px-3 py-2 rounded-md text-sm font-medium transition-colors outline-hidden " +
            "focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface " +
            (isActive ? "bg-accent/10 text-accent" : "text-fg-muted hover:bg-surface-2 hover:text-fg")
          }
        >
          Activity
        </NavLink>
        <NavLink
          to="/settings"
          className={({ isActive }) =>
            "block px-3 py-2 rounded-md text-sm font-medium transition-colors outline-hidden " +
            "focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface " +
            (isActive
              ? "bg-accent/10 text-accent"
              : "text-fg-muted hover:bg-surface-2 hover:text-fg")
          }
        >
          Settings
        </NavLink>
      </div>
    </aside>
  );
}
