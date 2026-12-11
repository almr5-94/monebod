# Research Director — Sprite & 2D Game Pipeline

## Goal

Audit reference imagery, API capabilities, and target runtime constraints (`Sprite Hop`, `Phaser 3`, `WebGL2`) before locking the proposal.

## Process

1. Check `nanobanana_core`, `rgba_asset_auditor`, `sprite_sheet_builder`, `live_surface_text`, and `image_to_2d_rpg` availability via `tool_registry`.
2. Inspect input reference dimensions, alpha channel presence, and C2PA `caBX` provenance.
3. For `2d_rpg`, identify foreground blockers, walkable zones, water hazards, and bridge spans in the source illustration.
4. For `live_text`, locate specular highlights, condensation/foam occluders, and curved surface normal direction.

## Output

Produce `research_brief` (`schemas/artifacts/research_brief.schema.json`).
