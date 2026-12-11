# Layout Director — Geospatial Strategy Map Pipeline

## Goal

Design the MapLibre GL JS viewport, tile-yield inspection HUD card, biome legend, and capital markers in `layout_plan`.

## Specifications

- Fullscreen `100vw x 100vh` MapLibre canvas over dark oceanic bathymetry (`#070D18`).
- Compact corner HUD card showing hovered H3 cell ID, Biome, Elevation (`m`), and `Food / Prod / Gold` yields in Latin digits `0-9` (`ar-KW-u-nu-latn` if RTL).
- Zero `vercel` branding or remote font CDN blocking offline headless capture.
