import type { Suggestion } from "../types";
import PosterCard from "./PosterCard";

export default function PosterGrid({
  rows, matched, selected, onToggle, selectedDetailId, onSelectDetail, onAction,
}: {
  rows: Suggestion[];
  matched: Set<string>;
  selected: Set<number>;
  onToggle: (id: number) => void;
  selectedDetailId: number | null;
  onSelectDetail: (id: number) => void;
  onAction: (id: number, action: string) => void;
}) {
  return (
    <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6">
      {rows.map((row) => (
        <PosterCard
          key={row.id}
          row={row}
          matched={matched}
          selected={selected.has(row.id)}
          isDetail={selectedDetailId === row.id}
          onToggle={onToggle}
          onSelectDetail={onSelectDetail}
          onAction={onAction}
        />
      ))}
    </div>
  );
}
