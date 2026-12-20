# Design Tokens

Semantic design tokens defined as CSS custom properties in `index.css`. Used via Tailwind color classes with `rgb(var(--token) / <alpha-value>)` function for alpha support.

## Color Tokens

All tokens are RGB values (space-separated, no commas) for interpolation with CSS alpha.

### Light Mode (default)

| Token | Value | Usage |
|-------|-------|-------|
| `--bg` | `249 250 251` | Page background |
| `--surface` | `255 255 255` | Card/container background |
| `--surface-2` | `244 246 248` | Elevated surface (hover, focus) |
| `--border` | `226 229 233` | Border colors |
| `--fg` | `17 20 24` | Primary text |
| `--fg-muted` | `100 110 122` | Secondary text (labels, hints) |
| `--fg-faint` | `148 158 168` | Tertiary text (disabled, very subtle) |
| `--accent` | `13 148 136` | Teal accent (buttons, highlights) |
| `--accent-fg` | `255 255 255` | Text on accent background |
| `--status-pending` | `217 119 6` | Pending state (amber) |
| `--status-approved` | `5 150 105` | Approved state (green) |
| `--status-banned` | `225 29 72` | Banned state (red) |
| `--status-removed` | `100 116 139` | Removed state (slate) |

### Dark Mode (`prefers-color-scheme: dark`)

| Token | Value | Usage |
|-------|-------|-------|
| `--bg` | `11 13 16` | Page background |
| `--surface` | `18 21 26` | Card/container background |
| `--surface-2` | `26 31 39` | Elevated surface (hover, focus) |
| `--border` | `38 44 54` | Border colors |
| `--fg` | `237 240 243` | Primary text |
| `--fg-muted` | `148 158 170` | Secondary text (labels, hints) |
| `--fg-faint` | `100 110 122` | Tertiary text (disabled, very subtle) |
| `--accent` | `45 212 191` | Teal accent (buttons, highlights) |
| `--accent-fg` | `8 12 14` | Text on accent background |
| `--status-pending` | `245 158 11` | Pending state (amber) |
| `--status-approved` | `16 185 129` | Approved state (green) |
| `--status-banned` | `244 63 94` | Banned state (red) |
| `--status-removed` | `148 163 184` | Removed state (slate) |

## Tailwind Color Classes

All tokens are exposed as Tailwind color classes:

- **Backgrounds:** `bg-bg`, `bg-surface`, `bg-surface-2`, `bg-border`
- **Text:** `text-fg`, `text-fg-muted`, `text-fg-faint`, `text-accent-fg`
- **Accents:** `bg-accent`, `text-accent`
- **Status:** `text-status-pending`, `text-status-approved`, `text-status-banned`, `text-status-removed`

Opacity modifiers work: `text-fg/50`, `bg-accent/10`.

## Font Stack

- **Display:** Space Grotesk (weights: 400, 600) — for headings and prominent text
- **Mono:** System mono fallback (ui-monospace, SFMono, Menlo, monospace) — for code

Use Tailwind classes: `font-display`, `font-mono`.
