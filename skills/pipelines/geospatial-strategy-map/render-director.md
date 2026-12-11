# Render Director — Geospatial Strategy Map Pipeline

## Goal

Execute the MapLibre static bundle build and Playwright 60 fps frame-to-MP4 encode (`print_render` / `render_report`).

## Render Checks

- `map.geojson` loads cleanly with zero WebGL/MapLibre geometry errors.
- Flyover MP4 uses `-pix_fmt yuv420p -movflags +faststart` and matches target `60 fps` frame count.
- Zero external font CDN or `vercel` references in built assets.
