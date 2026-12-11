# Brief Director — Website Builder Pipeline

## Goal

Collect site purpose, target framework (`vite_react`, `nextjs`, `astro`, or `pwa`), languages (`ar` RTL vs `en`), brand tokens, and self-hosted deployment target into `brief` / `print_brief`.

## Checklist

1. **Framework**: `vite_react` (default interactive React + TS), `nextjs` (App Router static/standalone), `astro`, or `pwa`.
2. **Languages & Direction**: `languages[]` (`ar` sets `dir="rtl"` + `lang="ar"` + mandatory `ar-KW-u-nu-latn` Latin digits `0-9`).
3. **Design Source**: Monebod style playbook (`styles/*.yaml`), Maison house (`maison/houses/*.yaml`), or custom palette/fonts.
4. **Pages & Features**: Route list, forms/CTAs, PWA offline support, and self-hosted target (nginx/Docker/systemd — zero Vercel).
