# Executive Producer — Dynamic Relighting Pipeline

## When to Use

Run the `dynamic-relighting` pipeline when transforming a static photograph into an interactive WebGL2/Three.js deferred PBR relighting experience (Cook-Torrance BRDF + 32-step IGN raymarched shadows) or a multi-azimuth lighting sweep MP4.

Read `skills/creative/dynamic-relighting.md` before executing any stage.

## Stage Flow

| Stage | Director | Core Tools | Gate |
|---|---|---|---|
| `brief` / `idea` | `brief-director` / `idea-director` | — | Confirm source photo, light type (spot/azimuth sweep), and delivery format (WebGL UI / MP4) |
| `research` / `proposal` / `concept` | `research-director` / `proposal-director` / `concept-director` | `dynamic_relight_engine` | Choose Pipeline A (real-time deferred PBR) vs Pipeline B (multi-angle sweep) |
| `scene_plan` / `layout` | `scene-director` / `layout-director` | — | Lock light trajectory, cone angle, material zones (lacquer vs matte brick) |
| `assets` | `asset-director` | `dynamic_relight_engine` | Extract 4 pixel-aligned non-constant G-buffers (`albedo`, `normal`, `depth`, `roughness`, `std > 1.0`) |
| `edit` | `edit-director` | `dynamic_relight_engine` | Tune `uDepthScale`, raymarch `delta < 0.06`, spotlight azimuth keyframes |
| `compose` / `render` | `compose-director` / `render-director` | `dynamic_relight_engine`, `video_compose`, `ffmpeg_mastering` | Emit `relight.frag.glsl` + `DeferredRelightEngine.ts` + optional sweep MP4 |
| `review` | `review-director` | `visual_qa_gate` | Verify `THREE.NoColorSpace` bindings, zero silhouette light leaks, non-plastic matte surfaces |
| `publish` | `publish-director` | `export_bundle` | Archive prior media to `components/` and export SHA-256 bundle |

## Governance Rules

- Never use local diffusion video models (`Wan`/`Hunyuan`/`LTX`/`ComfyUI` video); use Runway MCP only if AI video is required.
- Bind `normal.png`, `depth.png`, and `roughness.png` with `THREE.NoColorSpace` (never `SRGBColorSpace`).
- Keep prior G-buffers and renders in `components/` (never delete media).
- Use Latin digits `0-9` on all angle/intensity/LUT HUD sliders.
