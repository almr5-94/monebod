# Scene Director — Sprite & 2D Game Pipeline

## Goal

Produce `scene_plan` (and `scene_manifest.json` for 2D RPGs) defining entity bounding boxes, colliders, Y-sort layers, or frame-by-frame sprite poses.

## Process

1. **For `2d_rpg` (`image_to_2d_rpg` Stage 1)**:
   - Extract `entities[]` with `id`, `role` (`player | npc | obstacle | interactive | bridge | water | walkable`), normalized `0..1000` `box2d`, bottom-30% `collider2d`, and `ySortLayer`.
   - Ensure bridges explicitly overlap water polygons so `processCallback` lets the player cross safely.
2. **For `sprite_sheet`**:
   - Specify exact pose silhouettes for `idle`, `walk_1` (stride A), `walk_2` (stride B), and `action` (`Jump` lifted `14px`).
3. **For `halftone_shader`**:
   - Define target reveal duration, 4-octave `fbm` sweep angle, and chromatic RGB dispersion (`delta = 0.036`).
4. **For `live_text`**:
   - Define the normalized 4-point oriented `quad` around the curved label region.
