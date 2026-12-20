import { useQuery } from "@tanstack/react-query";
import { getSources } from "../api";

function parse(v: string): string[] {
  return v.split(",").map((s) => s.trim()).filter(Boolean);
}

export default function SourcesMultiSelect(
  { value, onChange }: { value: string; onChange: (v: string) => void },
) {
  const { data: sources = [] } = useQuery({ queryKey: ["sources"], queryFn: getSources });
  const selected = parse(value);

  const toggle = (name: string, on: boolean) => {
    const next = on ? [...selected, name] : selected.filter((s) => s !== name);
    // preserve registry order for stable output
    const ordered = sources.map((s) => s.name).filter((n) => next.includes(n));
    onChange(ordered.join(","));
  };

  return (
    <div className="space-y-1.5">
      <span className="text-xs font-medium text-fg-muted">Sources</span>
      <div className="grid grid-cols-2 gap-1.5">
        {sources.map((s) => (
          <label key={s.name} className="flex items-center gap-2 text-sm text-fg">
            <input
              type="checkbox"
              checked={selected.includes(s.name)}
              onChange={(e) => toggle(s.name, e.target.checked)}
              className="h-4 w-4 rounded border-border accent-accent outline-hidden
                         focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
            />
            <span>{s.label}</span>
          </label>
        ))}
      </div>
    </div>
  );
}
