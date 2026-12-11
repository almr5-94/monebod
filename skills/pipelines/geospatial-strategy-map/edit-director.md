# Edit Director — Geospatial Strategy Map Pipeline

## Goal

Configure MapLibre GL JS 4.7 `fill-extrusion` styling, `h3.gridDisk` 1-ring hover interactions, and deterministic flyover camera timings into `edit_decisions`.

## Key Controls

- Drive flyover camera (`map.jumpTo({ center, zoom, pitch, bearing })`) deterministically frame-by-frame inside `capture_flyover.mjs` rather than relying on wall-clock `flyTo()` animations.
- Ensure terrain extrusion colors, hex borders, and capital pins remain readable at both regional overview and close-up oblique angles.
