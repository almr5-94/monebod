# Review Director — Geospatial Strategy Map Pipeline

## Goal

Verify CRS `[lon, lat]` orientation, H3 cell validity, 3D extrusion fidelity, and policy compliance before handoff (`final_review`).

## Verification Rubric

1. **H3 & GeoJSON**: Every feature has `h3.is_valid_cell(id) == True`, coordinates in `[lon, lat]` order (e.g., CONUS `lon in [-130, -60]`, `lat in [20, 55]`), and closed polygon rings.
2. **Biome Yields & Extrusion**: All 9 Civ biomes render with distinct heights (`extrude_m`) and accurate `Food / Prod / Gold` HUD yields.
3. **Flyover QA**: `visual_qa_gate` passes with smooth non-frozen motion across `qa_contact_sheet_5x4.png`.
4. **Policy**: Zero Vercel, Latin digits `0-9` everywhere, prior media archived in `components/`.
