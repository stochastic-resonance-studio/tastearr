export default function GenreChips({ genres, matched }: { genres: string[]; matched: Set<string> }) {
  return (
    <span className="flex flex-wrap gap-1">
      {genres.map((g) => (
        <span key={g}
          className={"px-1.5 py-0.5 rounded-sm text-xs " +
            (matched.has(g) ? "text-accent ring-1 ring-accent/40" : "text-fg-muted bg-surface-2")}>
          {g}
        </span>
      ))}
    </span>
  );
}
