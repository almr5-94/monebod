# Proposal & Concept Director — Sprite & 2D Game Pipeline

## Goal

Lock the technical specification, resolution tier, thinking level, and cost budget in `proposal_packet` / `studio_proposal` before generating sprites or scene layers.

## Key Decisions

1. **API Surface & Tier**:
   - Sprite frames & debounced text: `1K` with `thinking_level="minimal"`.
   - 2D RPG maps & hero live-text: `2K` with `thinking_level="medium"`.
   - Dense `scene_manifest.json` perception: `thinking_level="high"`.
   - `8K` archival plates: require `output_gcs_uri` (`gs://...`).
2. **Atlas & Physics Contract**:
   - `1024x256` RGBA8888 PNG (`4 x 256x256`), `FOOT_Y = 242`, `14px` jump lift, TexturePacker JSON `pivot: {x: 0.5, y: 242/256}`.
   - Phaser 3 `gravity: { x: 0, y: 0 }`, Y-sorted depth, bottom-30% `collider2d`, static water collider with bridge `processCallback`.
3. **Budget & Fallback**: Estimate parallel call count (`4` poses + `1` clean plate) and declare `offline_deterministic` fallback behavior if `GEMINI_API_KEY` is absent.
