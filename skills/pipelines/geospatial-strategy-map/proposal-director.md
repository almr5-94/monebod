# Proposal & Concept Director — Geospatial Strategy Map Pipeline

## Goal

Lock the 9-biome classification rules, H3 grid resolution, GeoJSON schema (`geospatial_map`), and MapLibre + Playwright flyover architecture in `proposal_packet` / `studio_proposal`.

## Decisions to Lock

- **9 Strategy Biomes**: `Coast` (`1/0/2`, `0m`), `Marsh` (`2/0/1`, `2,000m`), `Grassland` (`2/1/1`, `4,000m`), `Plains` (`1/2/1`, `6,000m`), `Forest` (`1/2/0`, `9,000m`), `Desert` (`0/1/2`, `5,000m`), `Hills` (`1/3/1`, `18,000m`), `Mountain` (`0/2/0`, `42,000m`), `Urban Capital` (`2/3/5`, `14,000m`).
- **Renderer**: MapLibre GL JS 4.7 `fill-extrusion` layer + `h3.gridDisk(cell, 1)` hover highlight.
- **Capture**: Headless Playwright deterministic camera stepping at `60 fps` -> FFmpeg H.264 MP4 (`yuv420p`, `crf 16`).
