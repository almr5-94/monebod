# Research Director — Website Builder Pipeline

## Goal

Audit design tokens (`styles/*.yaml` / `maison/houses/*.yaml`), font licensing for local bundling, and Node/Vite/Playwright build tooling (`research_brief`).

## Process

1. Check `web_scaffold`, `web_design_bridge`, `web_qa_gate`, and `web_package_deploy` availability.
2. Inspect brand assets (`user_assets`) and verify local font files (no `fonts.googleapis.com` runtime dependencies).
3. Benchmark responsive breakpoints, RTL logical CSS requirements, and PWA caching rules if `pwa` is selected.
