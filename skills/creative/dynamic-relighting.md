# Dynamic Photorealistic Relighting (Layer 2 Master Guide)

This is the **Monebod** Layer 2 master guide for adding interactive directional lighting and geometrically consistent cast shadows to a single 2D photograph without building a 3D mesh.

## 1. Two Production Pipelines

| Pipeline | Runtime | Mechanism | Best For |
|---|---|---|---|
| **Pipeline A: Real-Time WebGL Deferred PBR** | `60–120 fps` interactive browser / Playwright capture | Extract 4 pixel-registered G-buffers once (`albedo`, `normal`, `depth`, `roughness`), then shade in Three.js + GLSL with Cook-Torrance BRDF & raymarched shadows | Interactive product/interior relighting, smooth pointer/azimuth sweeps |
| **Pipeline B: Diffusion Multi-Angle Sweep** | Offline batch | Multi-turn Nano Banana 3 lighting conditioning across discrete azimuths (`0°..360°`) or IC-Light stills (never local video diffusion — Runway MCP only for AI video) | Complex global illumination & bounce-light stills |

## 2. Step 1: Pixel-Registered G-Buffer Extraction

Extract four strictly aligned G-buffers at identical resolution and camera projection (via `gemini-nano-banana-3` when `GEMINI_API_KEY` is present, or deterministic Sobel surface normals + luminance metric depth + local material roughness fallback when offline):

1. **`albedo.png`** (sRGB): Flat, shadow-free diffuse surface color preserving fine textures (lacquer, wood grain, brick mortar).
2. **`normal.png`** (Linear `THREE.NoColorSpace`): Camera-space 3D surface normals (`R=X`, `G=Y`, `B=Z` toward camera) preserving crisp edges on thin geometry (guitar necks, chair spindles, frames).
3. **`depth.png`** (Linear `THREE.NoColorSpace`): Monocular metric depth (`1.0` = nearest foreground, `0.0` = farthest wall/window recess).
4. **`roughness.png`** (Linear `THREE.NoColorSpace`): Grayscale PBR roughness — glossy lacquer/glass `[0.12, 0.25]`, matte brick/fabric `[0.80, 0.96]`.

**QA Invariant**: All 4 G-buffers must be non-constant (`std > 1.0`) and pixel-aligned. Bind `normal`, `depth`, and `roughness` with `THREE.NoColorSpace` (never `SRGBColorSpace`) so gamma curves never skew normals or specular lobes.

## 3. Step 2: Cook-Torrance PBR & Screen-Space Raymarched Shadows (`relight.frag.glsl`)

- **Cook-Torrance Microfacet BRDF**:
  - `D_GGX(NdotH, roughness)` — Trowbridge-Reitz normal distribution function.
  - `G_Smith(NdotV, NdotL, roughness)` — Schlick-GGX geometry shadowing/masking.
  - `F_Schlick(cosTheta, F0)` — Fresnel reflectance (`F0 = mix(vec3(0.04), albedo, metalness)`).
- **Spotlight Cone & Attenuation**: Smooth radial cone mask (`smoothstep(outerCone, innerCone, cosAngle)`) + physically plausible inverse-square falloff.
- **32-Step IGN Screen-Space Raymarched Shadow (`computeShadow()`)**:
  - March `32` steps from surface point toward light position in screen/depth space, jittered by **Interleaved Gradient Noise (`ign`)** to convert banding into fine imperceptible dither.
  - Keep raymarch thickness threshold `delta < 0.06` so thin structures (guitar neck, cables) cast crisp shadows without leaking light.
- **Tone Mapping**: Finish with `acesFilm()` ACES Filmic curve before sRGB output.

## 4. Troubleshooting

- **Plastic sheen on matte brick/cloth**: `roughness.png` was loaded as sRGB or replaced by a uniform scalar. Bind `uRoughnessMap` as `THREE.NoColorSpace`.
- **Light leaks through thin silhouettes**: Raise `uDepthScale` contrast or tighten `delta < 0.06` in `computeShadow()`.

## 5. Monebod Tool

- `dynamic_relight_engine` (`tools/relighting/dynamic_relight.py`) — G-buffer extraction + offline Sobel fallback, `relight.frag.glsl`, Three.js `DeferredRelightEngine.ts`, interactive HTML canvas, and optional FFmpeg azimuth-sweep MP4 export.
