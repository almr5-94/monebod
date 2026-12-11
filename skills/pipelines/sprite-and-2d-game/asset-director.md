# Asset Director — Sprite & 2D Game Pipeline

## Goal

Generate, segment, and audit all 4-channel RGBA sprites, binary masks, entity cutouts, and clean background plates into `asset_manifest`.

## Process

1. **Archive First**: Move any previous outputs into `components/` before regenerating (never delete media).
2. **Sprite Generation (`sprite_sheet_builder`)**:
   - Generate `idle`, `walk_1`, `walk_2`, `action` in parallel (`background="transparent"`, `thinking_level="minimal"`).
   - Strip diffusion haze (`alpha < 12 -> 0`) and audit with `rgba_asset_auditor` (`channels == 4`, `zero_ratio >= 0.12`, `haze_ratio <= 0.03`, `border_leak_pixels <= 8`).
3. **Live Text Masks (`live_surface_text`)**:
   - Run `operation="generate_mask"` (`dilation_px=14`, `shape-rendering="crispEdges"`, hard threshold `>= 128 -> 255` else `0`) and verify pixel values are strictly `{0, 255}`.
   - Run `operation="inpaint_text"` anchored strictly to `(BASE_IMAGE_0, MASK_0)`.
4. **2D RPG Decomposition (`image_to_2d_rpg`)**:
   - Segment entity RGBA cutouts and inpaint `background_clean.png` (`thinking_level="medium"`).
5. **Provenance**: Run `rgba_asset_auditor(operation="check_c2pa")` to verify `caBX` chunk status and archive source PNGs via `preserve_c2pa_save()`.
