# Brief & Idea Intake — Sprite & 2D Game

## Goal

Turn the user's request and reference artwork into a scoped brief (`brief` / `print_brief`) specifying the exact 2D game or Nano Banana 3 asset deliverable.

## Checklist

1. Classify deliverable mode:
   - `sprite_sheet`: 4-frame `1024x256` RGBA sheet (`idle`, `walk_1`, `walk_2`, `action`) + TexturePacker `atlas.json`.
   - `live_text`: Specular curved-surface inpainting with strict `{0, 255}` binary mask.
   - `2d_rpg`: Single image -> `scene_manifest.json` + RGBA cutouts + clean background + Phaser 3 runtime.
   - `halftone_shader`: GLSL ES 3.00 WebGL2 dot-matrix reveal shader + interactive canvas tester.
2. Capture `view` (`platformer | isometric | top-down`), primary `action` (default `"Jump"`), `reference_image` path, and target FPS (`2–24` for sprite preview, `60` for Phaser/WebGL2).
3. Record Latin-digit (`0-9`) requirement for all HUD counters and UI readouts.

## Checkpoint

Present a plain-language scope summary and checkpoint `brief`/`idea` as `awaiting_human` until confirmed.
