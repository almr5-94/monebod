# Asset Director — Dynamic Relighting Pipeline

## Goal

Generate and validate the 4 pixel-registered G-buffers (`albedo.png`, `normal.png`, `depth.png`, `roughness.png`) into `asset_manifest`.

## Process

1. Archive any prior G-buffers or renders to `components/` (never delete media).
2. Run `dynamic_relight_engine` to extract `albedo.png`, `normal.png`, `depth.png`, and `roughness.png` (via `gemini-nano-banana-3` or deterministic Sobel/luminance fallback).
3. Verify exact dimension match with source image and non-constant variance (`std > 1.0`) across all 4 maps.
4. Verify roughness separation: glossy lacquer/glass `[0.12, 0.25]` vs matte brick/fabric `[0.80, 0.96]`.
