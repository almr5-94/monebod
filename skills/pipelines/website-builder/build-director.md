# Build, Render & Compose Director — Website Builder Pipeline

## Goal

Compile TypeScript (`tsc --noEmit`), build the production `dist/` static bundle, and stage self-hosted deployment configs (`render_report`).

## Process

1. Run `tsc --noEmit` and `npm run build` (via `web_qa_gate` / `web_package_deploy`).
2. Verify `dist/` output contains bundled assets and local fonts with zero external font CDN calls.
3. Generate local `nginx.conf` / `Dockerfile` / `systemd` config via `web_package_deploy` (zero Vercel).
