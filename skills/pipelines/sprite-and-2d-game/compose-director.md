# Compose & Render Director — Sprite & 2D Game Pipeline

## Goal

Pack final sprite sheets, compile Phaser 3 / WebGL2 runtime bundles, and produce verifiable preview captures (`render_report` / `print_render`).

## Process

1. **Sprite Sheet Export**: Emit `sheet.png` (`1024x256` RGBA8888) and `atlas.json` (TexturePacker JSON Hash with `pivot: {x: 0.5, y: 242/256}` and `animations`) + interactive `sprite_tester.html`.
2. **Halftone Shader**: Emit `halftoneReveal.vert.glsl` + `halftoneReveal.frag.glsl` (GLSL ES 3.00 bufferless fullscreen triangle `POS[gl_VertexID]`) and `halftone_preview.html`.
3. **2D RPG Bundle**: Emit `SceneFromImage.ts`, `main.ts`, `index.html`, `scene_manifest.json`, and `background_clean.png`.
4. **Live Text Export**: Emit edited PNG preserving unmasked pixels and C2PA provenance archive.
