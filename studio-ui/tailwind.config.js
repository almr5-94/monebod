/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: ["selector", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bg)",
        surface: "var(--surface)",
        "surface-2": "var(--surface-2)",
        "surface-3": "var(--surface-3)",
        border: "var(--border)",
        "border-soft": "var(--border-soft)",
        ink: "var(--text)",
        "ink-2": "var(--text-2)",
        "ink-3": "var(--text-3)",
        amber: {
          studio: "var(--amber)",
          dim: "var(--amber-dim)",
        },
        signal: {
          green: "var(--green)",
          red: "var(--red)",
          blue: "var(--blue)",
        },
        paper: {
          cream: "var(--cream)",
          shade: "var(--cream-shade)",
          ink: "var(--cream-ink)",
          muted: "var(--cream-ink-2)",
        },
      },
      fontFamily: {
        sans: ["var(--sans)"],
        mono: ["var(--mono)"],
        display: ["var(--display)"],
        editorial: ["var(--editorial)"],
        arabic: ["var(--arabic)"],
      },
      boxShadow: {
        script: "var(--script-shadow)",
        console: "0 18px 48px -24px rgba(0, 0, 0, 0.72)",
      },
    },
  },
  plugins: [],
};
