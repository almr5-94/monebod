# Executive Producer — Sprite & 2D Game Pipeline

## When to Use

Run the `sprite-and-2d-game` pipeline when producing Nano Banana 3 RGBA sprite sheets (`1024x256` + TexturePacker JSON atlas), live curved-surface text edits (`{0, 255}` binary masks), WebGL2 dot-matrix halftone shaders, or single-image-to-playable Phaser 3 2D RPG worlds.

Read `skills/core/nanobanana-3.md` before executing any stage.

## Stage Flow

Canonical flow: `brief -> concept -> layout -> assets -> edit -> compose -> review -> publish` (or `research -> proposal -> scene_plan -> assets -> edit -> compose -> publish` depending on manifest).

| Stage | Director | Core Tools | Gate |
|---|---|---|---|
| `brief` / `idea` | `brief-director` / `idea-director` | — | Confirm target deliverable (`sprite_sheet`, `live_text`, `halftone_shader`, `2d_rpg`) |
| `research` / `proposal` / `concept` | `research-director` / `proposal-director` / `concept-director` | `nanobanana_core` | Lock resolution tier (`1K`/`2K`/`4K`/`8K` `gs://`), thinking level, offline fallback flag |
| `scene_plan` / `layout` | `scene-director` / `layout-director` | `image_to_2d_rpg` | Approve `scene_manifest.json` (`0..1000` `box2d`, `collider2d`) or `1024x256` tile spec |
| `assets` | `asset-director` | `nanobanana_core`, `rgba_asset_auditor`, `live_surface_text`, `sprite_sheet_builder` | Pass alpha haze (`haze_ratio <= 0.03`) and `{0, 255}` binary mask checks |
| `edit` | `edit-director` | `sprite_sheet_builder`, `image_to_2d_rpg` | Wire `WALK_SEQ=[1,0,2,0]`, Phaser `SceneFromImage.ts` water/bridge `processCallback` |
| `compose` / `render` | `compose-director` / `render-director` | `sprite_sheet_builder`, `image_to_2d_rpg` | Export `sheet.png` + `atlas.json`, `halftone_preview.html`, or playable RPG bundle |
| `review` | `review-director` | `rgba_asset_auditor` | Verify `caBX` C2PA chunk, non-blank WebGL2 `gl.readPixels`, zero bridge/water clipping |
| `publish` | `publish-director` | `export_bundle` | Archive superseded media to `components/` and package SHA-256 bundle |

## Governance Rules

- Never delete previous generated sprites or textures; move superseded media to `components/`.
- Anchor every `live_surface_text` edit to immutable `(BASE_IMAGE_0, MASK_0)` — never chain-edit prior outputs.
- Require `output_gcs_uri` (`gs://...`) whenever requesting `8K` (`8192x8192`) output.
- Use Latin digits `0-9` on all HUD counters, frame indices, and export dialogs.
