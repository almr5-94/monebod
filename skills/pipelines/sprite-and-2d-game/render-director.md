# Render Director — Sprite & 2D Game Pipeline

## Goal

Execute final deterministic sheet packing, shader compilation, or TypeScript/Phaser bundle build into `print_render` / `render_report`.

## Checks During Render

- Confirm `sheet.png` dimensions are exact `1024x256` RGBA (`4` channels).
- Confirm `atlas.json` parses cleanly and every frame key (`idle`, `walk_1`, `walk_2`, `action`) maps to its exact `[0, 256, 512, 768]` x-offset.
- Confirm WebGL2 halftone preview compiles shaders without errors and `gl.readPixels` is non-blank.
- Confirm all UI numbers use Latin digits `0-9`.
