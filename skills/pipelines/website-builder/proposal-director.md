# Proposal Director — Website Builder Pipeline

## Goal

Lock the web framework, design token bridge, RTL/Latin-digit formatting contract, and self-hosted deployment target in `proposal_packet`.

## Decisions to Lock

- **Framework**: `vite_react` / `nextjs` (non-Vercel `output: 'export'` or standalone) / `astro` / `pwa`.
- **Token Mapping**: `web_design_bridge` mapping `styles/*.yaml` / `maison/houses/*.yaml` -> CSS custom properties & Tailwind tokens.
- **Localization**: `src/utils/formatters.ts` pinned to `ar-KW-u-nu-latn` (`0-9` only) + logical CSS (`margin-inline`, `padding-inline`).
- **Hosting**: Local static `dist/` tarball + nginx/Docker/systemd (zero Vercel).
