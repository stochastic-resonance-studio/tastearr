export default function ScoreChip({ score }: { score: number | null }) {
  return <span className="font-mono tabular-nums text-sm text-accent">{score ?? "—"}</span>;
}
