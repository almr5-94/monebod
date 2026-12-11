# Executive Producer — Geospatial Strategy Map Pipeline

## When to Use

Run the `geospatial-strategy-map` pipeline when building interactive Civilization-style H3 hexagonal 3D strategy maps (`MapLibre GL JS 4.7` `fill-extrusion` + `h3.gridDisk` hover) and deterministic 60 fps Playwright flyover videos from USGS 3DEP DEM, MRLC NLCD Land Cover, and Census TIGER/Line public datasets (or `offline_sample=True` synthetic terrain).

Read `skills/creative/cv-biomechanics-and-h3-maps.md` before executing any stage.

## Stage Flow

| Stage | Director | Core Tools | Gate |
|---|---|---|---|
| `brief` / `idea` | `brief-director` / `idea-director` | — | Confirm geographic bounds, H3 resolution, deliverable (interactive map &/or 60fps flyover MP4) |
| `research` / `proposal` / `concept` | `research-director` / `proposal-director` / `concept-director` | `h3_strategy_map` | Verify GDAL + `h3` v4 + `MapLibre GL JS 4.7` vs `offline_sample=True` |
| `script` | `script-director` | — | Define flyover camera narrative waypoints (coasts, mountains, capitals) |
| `scene_plan` / `layout` | `scene-director` / `layout-director` | `h3_strategy_map` | Lock 9-biome color/yield table, `extrude_m` formula, dark oceanic bathymetry UI |
| `assets` | `asset-director` | `h3_strategy_map` | GDAL `EPSG:4326` reprojection + H3 tessellation -> `[lon, lat]` closed `map.geojson` |
| `edit` | `edit-director` | `h3_strategy_map` | `h3.gridDisk(cell, 1)` hover state, capital pins, 60fps spline flyover keyframes |
| `compose` / `render` | `compose-director` / `render-director` | `h3_strategy_map`, `ffmpeg_mastering` | Interactive Vite/MapLibre web bundle + deterministic Playwright 60fps MP4 |
| `review` | `review-director` | `visual_qa_gate`, `web_qa_gate` | Verify `h3.is_valid_cell`, `[lon, lat]` orientation, zero Vercel, Latin digits `0-9` |
| `publish` | `publish-director` | `web_package_deploy`, `export_bundle` | Archive prior outputs to `components/` and package self-hosted map + flyover MP4 |

## Governance Rules

- **CRITICAL CRS GUARD**: `h3.cell_to_boundary()` returns `(lat, lon)`; GeoJSON & MapLibre **MUST** receive `[lon, lat]` with closed polygon rings!
- **Zero Vercel**: Never generate `vercel.json` or `@vercel/*` dependencies for the interactive web map.
- **Latin Digits `0-9`**: All Food/Prod/Gold yields, elevation meters, and coordinates use ASCII `0-9`.
- **Keep-Media**: Move superseded GeoJSON/video exports to `components/` instead of deleting.
