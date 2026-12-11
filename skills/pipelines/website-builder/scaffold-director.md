# Scaffold Director — Website Builder Pipeline

## Goal

Initialize the clean web repository structure via `web_scaffold` with zero Vercel artifacts and built-in `ar-KW-u-nu-latn` Latin-digit formatting.

## Process

1. Run `web_scaffold` for the elected framework (`vite_react`, `nextjs`, `astro`, or `pwa`), passing `rtl=True` when Arabic is required.
2. Verify `src/utils/formatters.ts` pins `ar-KW-u-nu-latn` (`0-9` only) and `index.html` sets `dir="rtl"` / `lang="ar"` when `rtl=True`.
3. Verify zero `vercel.json` or `@vercel/*` packages exist in `package.json`.
