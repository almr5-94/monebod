# Render Director — Dynamic Relighting Pipeline

## Goal

Execute deterministic WebGL2 shader preview verification and optional FFmpeg azimuth sweep encoding (`print_render` / `render_report`).

## Render Checks

- `relight.frag.glsl` compiles with zero GLSL ES 3.00 / WebGL2 warnings or errors.
- All 4 G-buffer textures bind cleanly with zero CORS/missing-file errors.
- Optional MP4 uses `-pix_fmt yuv420p -movflags +faststart` and passes `visual_qa_gate`.
