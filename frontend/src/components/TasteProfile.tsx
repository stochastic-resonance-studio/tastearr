import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { getProfile } from "../api";

export default function TasteProfile() {
  const { data } = useQuery({ queryKey: ["profile"], queryFn: getProfile });
  const genres = data?.top_genres ?? [];
  if (genres.length === 0) return null;

  return (
    <Link to="/taste" className="block rounded-md border border-border bg-surface-2 p-3 hover:border-fg-faint transition-colors">
      <h2 className="text-xs font-semibold uppercase tracking-wide text-fg-muted mb-1">
        Taste profile
      </h2>
      <p className="text-xs text-fg-faint mb-2">{data?.total_artists ?? 0} artists</p>
      <ul className="space-y-1 text-sm">
        {genres.slice(0, 5).map((g) => (
          <li key={g.genre} className="flex items-center justify-between gap-2">
            <span className="truncate text-fg">{g.genre}</span>
            <span className="font-mono tabular-nums text-xs text-fg-faint">{g.weight}</span>
          </li>
        ))}
      </ul>
    </Link>
  );
}
