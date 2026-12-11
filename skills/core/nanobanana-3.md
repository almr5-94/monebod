# Nano Banana 3 Core API, RGBA Sprites & 2D Games (Layer 2 Master Guide)

This is the **Monebod** Layer 2 master guide for Google Nano Banana 3 (`gemini-nano-banana-3`), native 4-channel RGBA transparency, binary mask live surface text editing, Sprite Hop 4-frame sprite-sheet atlases, single-image-to-2D-RPG decomposition, and WebGL2 halftone reveal shaders.

## 1. Core API & SDK Surfaces

Nano Banana 3 (`gemini-nano-banana-3`) is exposed through two Gemini SDK surfaces (`google-genai` in Python, `@google/genai` in TypeScript) using `GEMINI_API_KEY`:

| Capability | Interactions API (`client.interactions.create`) | `generateContent` API (`models.generate_content`) |
|---|---|---|
| Best for | Stateful sessions, native RGBA sprites, rapid prototyping | Stateless `BASE_IMAGE` + `MASK` inpainting, dense JSON perception |
| Transparency | `response_format: { background: "transparent" \| "opaque" \| "auto", mime_type: "image/png" }` | `image_config: { background: "transparent" \| "opaque" \| "auto", output_mime_type: "image/png" }` |
| Task modes | `generation_config.image_config.task: "upscale" \| "svg_layering"` | `image_config.task: "UPSCALE" \| "SVG_LAYERING"` |
| Mask tagging | Stateful interaction input array | `Part.image_metadata.reference_type: "BASE_IMAGE" \| "MASK"` |
| Resolution tiers | `"1K"` / `"2K"` / `"4K"` / `"8K"` | `"1K"` / `"2K"` / `"4K"` / `"8K"` |
| Thinking level | `"minimal"` / `"medium"` / `"high"` | `"minimal"` / `"medium"` / `"high"` |

### Resolution Tiers & Mandatory 8K GCS Guard

- `1K` (`1024x1024`, `1344x768`, `1152x896`): Inline base64 — sprite frames, live-text previews, UI icons.
- `2K` (`2048x2048`, `2688x1536`, `2304x1792`): Inline base64 — final live-text hero renders, 2D RPG maps.
- `4K` (`4096x4096`, `5376x3072`, `4608x3584`): Inline or GCS — high-DPI web heroes, print masters.
- `8K` (`8192x8192`, `10752x6144`, `9216x7168`): **MUST** pass `output_gcs_uri` (`gs://bucket/prefix/`) because 35–95 MB PNGs exceed inline JSON limits.

### Thinking Levels & Retry Budget

- `minimal`: Lowest TTFB — mandatory for parallel 4-frame sprite sheets and debounced keystroke live-text previews.
- `medium`: Balanced spatial reasoning — curved specular typography and clean background inpainting.
- `high`: Deep spatial deliberation — dense `scene_manifest.json` perception extraction and `SVG_LAYERING`.
- Wrap API calls with full-jitter exponential backoff (`with_nanobanana_retry`) on HTTP `429`, `500`, `503`.

## 2. Monebod Tools & Provenance

| Tool Name | Purpose |
|---|---|
| `nanobanana_core` | Interactions + `generateContent` wrapper, `UPSCALE`/`SVG_LAYERING`, 8K `gs://` guard, offline deterministic fallback |
| `rgba_asset_auditor` | Alpha-channel QA (`channels == 4`, `zero_ratio >= 0.12`, `haze_ratio <= 0.03`, `border_leak_pixels <= 8`), haze cleanup (`alpha < 12 -> 0`), and `caBX` C2PA PNG chunk verification |
| `live_surface_text` | Oriented quad expansion (`dilation_px=14`), strict `{0, 255}` binary mask rasterization, immutable `BASE_IMAGE_0 + MASK_0` inpainting |
| `sprite_sheet_builder` | Parallel 4-pose generation (`idle`, `walk_1`, `walk_2`, `action`), global uniform scaling, `FOOT_Y = 242` grounding (`14px` lift on jump), `1024x256` RGBA8888 PNG + TexturePacker JSON `atlas.json` |
| `image_to_2d_rpg` | Stage 1 `scene_manifest.json` (`0..1000` `box2d`, bottom-30% `collider2d`, `ySortLayer`), Stage 2 RGBA cutouts + `background_clean.png`, Stage 3 Phaser 3 `SceneFromImage.ts` |

### C2PA & Keep-Media Policy

- Nano Banana 3 embeds **SynthID** (RGB frequency domain) and **C2PA** (`caBX` JUMBF ancillary PNG chunk). Standard Pillow/Sharp/Canvas re-saves drop `caBX` unless preserved via `preserve_c2pa_save()` or archived originals.
- **Never delete prior media**: move replaced or superseded renders into `components/` inside the project directory before writing updated outputs.

## 3. Sprite Hop Sheet & Atlas Invariants

1. Generate `idle`, `walk_1`, `walk_2`, and `action` (`Jump`) in parallel from a single uploaded reference image using `background: "transparent"` and `thinking_level: "minimal"`.
2. Clean diffusion haze (`alpha < 12 -> 0`), compute tight `trimBox` across all 4 frames, and derive one unified `scale = (256 - 32) / maxDim` so character proportions never jitter between frames.
3. Pin grounded frames to `FOOT_Y = 242` inside each `256x256` tile; lift the `Jump` frame by `14px`.
4. Emit `1024x256` RGBA8888 `sheet.png` + TexturePacker JSON Hash `atlas.json` with `pivot: {x: 0.5, y: 242/256}` and `animations` map (`WALK_SEQ = [1, 0, 2, 0]`).
5. Preview on scenery-free `720x380` HTML5 Canvas (`Studio`, `Checker`, `Dark` backdrops, `2–24 FPS`, parabolic jump arc `4 * u * (1 - u) * 76`).

## 4. Strict Binary Mask & Live Surface Text Editing

- Anti-aliased gray fringe (`1..254`) in masks causes specular halo seams on curved metal/glass.
- Expand the normalized 4-point quad outward from its centroid by `12–18 px` (`dilation_px = 14`), rasterize with `shape-rendering="crispEdges"`, and hard-threshold `>= 128 ? 255 : 0` so pixel values are strictly `{0, 255}`.
- Always anchor edits to immutable `(BASE_IMAGE_0, MASK_0, targetText_N)` — never chain-edit output `N-1` — preserving foam droplets, reflections, and background identically.

## 5. Single Image to Playable 2D RPG Pipeline

1. **Perception (`scene_manifest.json`)**: Extract entities with `id`, `role` (`player | npc | obstacle | interactive | bridge | water | walkable`), normalized `0..1000` `box2d`, bottom-30% `collider2d`, and `ySortLayer`.
2. **Decomposition**: Segment RGBA entity sprites and inpaint `background_clean.png` (removing foreground entities cleanly).
3. **Phaser 3 Runtime (`SceneFromImage.ts`)**: `Arcade.Physics` with `gravity: { x: 0, y: 0 }`, depth sorted dynamically by `footY`, WASD/Arrow movement, `[E]` interaction HUD, and static water colliders gated by `processCallback`: `!bridgeZones.some(b => Phaser.Geom.Rectangle.ContainsPoint(b, foot))`.

## 6. WebGL2 Dot-Matrix / Halftone Reveal Shader

- Use bufferless GLSL ES 3.00 fullscreen triangle (`POS[gl_VertexID]`) with 4-octave `fbm` diagonal sweep, chromatic RGB Gaussian dispersion (`delta = 0.036`), rounded mask (`roundedMask`), and wave-coupled target reveal.
- Verify headless WebGL2 compilation and non-blank `gl.readPixels` before marking any shader asset complete.
