# Edit Director — Sprite & 2D Game Pipeline

## Goal

Assemble animation sequences, TexturePacker frame mappings, shader timing curves, and Phaser 3 gameplay logic into `edit_decisions`.

## Process

1. **Sprite Animation Timing**:
   - Map `WALK_SEQ = [1, 0, 2, 0]` (`walk_1 -> idle -> walk_2 -> idle`) and parabolic jump curve `4 * u * (1 - u) * 76`.
   - Verify uniform scale across all 4 frames so there is zero frame-to-frame pop.
2. **2D RPG Gameplay (`SceneFromImage.ts`)**:
   - Configure Arcade Physics (`gravity: 0`), Y-sorted depth updates per tick, WASD/Arrow movement, and `[E]` proximity NPC/interactive dialog triggers.
   - Bind water static collider `processCallback`: `!bridgeZones.some(b => Phaser.Geom.Rectangle.ContainsPoint(b, foot))`.
3. **Halftone Reveal**:
   - Tune reveal progress `uProgress` (`0.0 -> 1.0`), `fbm` noise scale, and chromatic wave dispersion (`delta = 0.036`).
