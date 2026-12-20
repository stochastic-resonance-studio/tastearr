function tok(name) { return `rgb(var(--${name}) / <alpha-value>)`; }
export default {
  darkMode: "media",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: tok("bg"), surface: tok("surface"), "surface-2": tok("surface-2"),
        border: tok("border"), fg: tok("fg"), "fg-muted": tok("fg-muted"),
        "fg-faint": tok("fg-faint"), accent: tok("accent"), "accent-fg": tok("accent-fg"),
        status: {
          pending: tok("status-pending"), approved: tok("status-approved"),
          banned: tok("status-banned"), removed: tok("status-removed"),
        },
      },
      fontFamily: {
        display: ['"Space Grotesk"', "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
};
