# Proposal & Concept Director — Dynamic Relighting Pipeline

## Goal

Lock the G-buffer extraction method, Cook-Torrance BRDF shader parameters, and deliverable targets in `proposal_packet` / `studio_proposal`.

## Decisions to Lock

- **G-Buffer Stack**: 4 pixel-registered PNGs (`albedo.png`, `normal.png`, `depth.png`, `roughness.png`) verified non-constant (`std > 1.0`).
- **Shading Model**: Cook-Torrance (`D_GGX`, `G_Smith`, `F_Schlick`), inverse-square attenuation, spotlight cone, `acesFilm()` tone mapping, and 32-step IGN screen-space raymarched shadow `computeShadow()`.
- **Output Format**: Standalone HTML/Three.js interactive viewer + optional FFmpeg azimuth sweep MP4 (`yuv420p`, `crf 16`).
