# Executive Producer — 3D World & Film Pipeline

## When to Use

Run the `3d-world-and-film` pipeline for continuous 3D environments, procedural `bpy` animated films (e.g., `badger_stationmaster`, `lighthouse`), Blender MCP scenes, Three.js WebGPU/TSL dioramas, React Three Fiber + `@remotion/three` compositions, Babylon.js WebGPU/Havok scenes, or zero-external-asset procedural worlds (`turtle_black_hole`, `twisted_skyline`, `stone_murmuration`) paired with procedural DSP audio.

Read `skills/core/blender-mcp-and-3d-engines.md` and `skills/creative/procedural-worlds-and-dsp-audio.md` first.

## Stage Flow

| Stage | Director | Core Tools | Gate |
|---|---|---|---|
| `research` / `idea` | `research-director` / `idea-director` | `gpu_preflight` | Select 3D engine (`blender_procedural_film`, `blender_mcp_bridge`, `threejs_world`, `babylon_scene`, `procedural_zero_asset_worlds`) |
| `proposal` | `proposal-director` | `threejs_asset_catalog` | Lock fidelity tier, render engine, audio plan (`procedural_dsp_synth`), cost & sample |
| `script` | `script-director` | — | Narrative beats, camera movement cues, optional sparse titles/narration |
| `scene_plan` | `scene-director` | `threejs_world`, `blender_world` | Define continuous coordinate system, camera keyframes, `AgX`/`ACESFilmic` look |
| `assets` | `asset-director` | `blender_mcp_bridge`, `glb_optimizer`, `threejs_asset_catalog`, `procedural_dsp_synth` | Validated GLBs (`0x46546C67`), `bmesh` rigs, HDRIs, 48 kHz WAV stems |
| `edit` | `edit-director` | `blender_procedural_film`, `babylon_scene` | Deterministic `BEZIER`/`AUTO_CLAMPED` FCurves, `window.__renderFrame` / `__stepFrame` |
| `compose` | `compose-director` | `blender_mcp_bridge`, `video_compose`, `ffmpeg_mastering` | Detached CLI `blender --background --render-anim` or Playwright `image2pipe` + `-14 LUFS` mux |
| `review` | `review-director` | `visual_qa_gate` | BT.709 blank/freeze check, zero `webglcontextlost`, `5x4` contact sheet |
| `publish` | `publish-director` | `export_bundle` | Archive prior media to `components/` and package SHA-256 bundle |

## Governance Rules

- **Port `9876` Deadlock Guard**: NEVER run `animation=True` inside `execute_blender_code` over `127.0.0.1:9876`. Save `.blend` and invoke detached `blender --background ... --render-anim`.
- **Zero `requestAnimationFrame` Export**: Every JS/TS 3D engine MUST expose deterministic frame stepping (`__renderFrame`, `__captureFrame`, `__stepFrame`).
- **Keep-Media**: Move superseded `.blend`, frames, or renders to `components/` (never delete).
