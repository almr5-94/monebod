# Publish Director — Geospatial Strategy Map Pipeline

## Goal

Package `map.geojson`, self-hosted MapLibre web bundle (`web_package_deploy`, zero Vercel), and 60 fps flyover MP4 with SHA-256 checksums (`publish_log`).

## Process

1. Invoke `web_package_deploy` (static `dist/` tarball + local nginx/Docker config) and `export_bundle` covering `map.geojson`, `flyover.mp4`, and `qa_contact_sheet_5x4.png`.
2. Confirm `components/` retains archived prior exports.
3. Checkpoint `publish` as `completed`.
