# Review Director — Sprite & 2D Game Pipeline

## Goal

Run objective automated QA and visual inspection across generated RGBA sprites, binary masks, WebGL2 shaders, and 2D RPG collisions before human handoff.

## Verification Rubric

1. **RGBA Quality (`rgba_asset_auditor`)**: `channels == 4`, `zero_ratio >= 0.12`, `haze_ratio <= 0.03`, `border_leak_pixels <= 8`.
2. **Binary Mask Integrity**: Pixel values in `MASK_0` belong strictly to `{0, 255}` (no `1..254` anti-aliased fringe).
3. **C2PA Provenance**: `caBX` chunk check logged and raw source archived.
4. **WebGL2 Halftone**: `window.__halftoneCompiled === true` and `window.__halftoneNonBlank === true`.
5. **2D RPG Gameplay**: Player walks over bridge tiles without water collision, blocks on water outside bridges, and depth-sorts cleanly behind/in front of obstacles.
6. **Keep-Media**: Prior renders archived in `components/`, never deleted.
