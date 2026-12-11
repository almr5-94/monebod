# Compose & Render Director — Dynamic Relighting Pipeline

## Goal

Compile `relight.frag.glsl` + `DeferredRelightEngine.ts` + interactive HTML canvas, and optionally encode an azimuth-sweep MP4 (`render_report` / `print_render`).

## Process

1. Emit `relight.frag.glsl` (Cook-Torrance `D_GGX`, `G_Smith`, `F_Schlick`, `computeShadow()`, `acesFilm()`), `DeferredRelightEngine.ts`, and `relight_preview.html`.
2. Verify shader compilation in headless WebGL2 (`gl.readPixels` non-blank).
3. If video output is requested, capture deterministic sweep frames via Playwright and encode H.264 MP4 (`yuv420p`, `crf 16`, `-movflags +faststart`) via `ffmpeg_mastering`.
